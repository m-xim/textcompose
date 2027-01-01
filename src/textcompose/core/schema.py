from annotationlib import Format as AnnFormat
from enum import StrEnum
from inspect import Parameter
from types import UnionType
from typing import (
    TYPE_CHECKING,
    Annotated,
    Any,
    NamedTuple,
    TypeVar,
    Union,
    get_args,
    get_origin,
    get_type_hints,
)

from textcompose.core.errors import SchemaError
from textcompose.core.registry import find_node_renderer, parameters
from textcompose.core.require import Require

if TYPE_CHECKING:
    from textcompose.core.format import Target
    from textcompose.core.node import Kind, Node


class SlotRole(StrEnum):
    CHILD = "child"
    CHILDREN = "children"
    ITEMS = "items"
    PARAM = "param"


class ArgSource(StrEnum):
    SLOT = "slot"
    OPTION = "option"
    FRAME = "frame"
    ENV = "env"
    NODE = "node"
    COMPILER = "compiler"
    FORMAT = "format"


class RenderSide(StrEnum):
    FORMAT = "format"
    NODE = "node"


type BindingPlanKey = type


class SlotSpec(NamedTuple):
    name: str
    role: SlotRole
    kind: type[Kind] | None
    require: Require | None = None
    text_rules: bool = False


class ArgBinding(NamedTuple):
    source: ArgSource
    name: str
    option_type: type | None = None
    default: Any = Parameter.empty


class BindingPlan(NamedTuple):
    side: RenderSide
    method_name: str
    bindings: tuple[ArgBinding, ...]
    required_slots: tuple[str, ...]
    slots_to_compile: tuple[SlotSpec, ...] = ()
    schema_requirements: tuple[tuple[str, Require], ...] = ()


def extract_node_schema(
    cls: type,
    *,
    content_alias: Any,
    items_alias: Any,
    lazy_alias: Any,
    kind_base: type,
    block_cls: type,
    node_base: type,
) -> dict[str, SlotSpec]:
    type_params = {t.__name__: t for t in getattr(cls, "__type_params__", ())}
    try:
        hints = get_type_hints(cls.__init__, localns=type_params, include_extras=True)
    except NameError as exc:
        raise SchemaError(
            f"{cls.__name__}.__init__: annotation name {exc.name!r} is not available at runtime "
            "(avoid importing slot types under TYPE_CHECKING)"
        ) from exc

    schema: dict[str, SlotSpec] = {}
    for param in parameters(cls.__init__, skip_self=True):
        name = param.name
        if name in ("when", "opts"):
            continue

        hint = hints.get(name)
        requirement = None
        if get_origin(hint) is Annotated:
            hint, *metadata = get_args(hint)
            requirements = [item for item in metadata if isinstance(item, Require)]
            if len(requirements) > 1:
                raise SchemaError(f"{cls.__name__}.__init__: multiple Require rules on {name!r}")
            requirement = requirements[0] if requirements else None
        many = param.kind is Parameter.VAR_POSITIONAL
        origin = get_origin(hint)
        if origin is not content_alias and origin is not items_alias and origin is not lazy_alias:
            unwrapped = unwrap_type_alias(hint)
            if unwrapped is not hint:
                hint = unwrapped
                origin = get_origin(hint)

        if origin is content_alias or origin is items_alias:
            args = get_args(hint)
            raw_kind = args[0] if args else None
            slot_kind = resolve_slot_kind(raw_kind, kind_base, block_cls)
            is_items = origin is items_alias
            if is_items and not many:
                raise SchemaError(f"{cls.__name__}.__init__: {name!r} uses Items[...] which is only valid on *args")
            role = SlotRole.ITEMS if is_items else (SlotRole.CHILDREN if many else SlotRole.CHILD)
            if requirement is not None and requirement.raw:
                raise SchemaError(f"{cls.__name__}.__init__: Require(raw=True) is only valid on parameter slots")
            schema[name] = SlotSpec(name=name, role=role, kind=slot_kind, require=requirement, text_rules=False)
        elif isinstance(hint, type) and issubclass(hint, node_base):
            if requirement is not None and requirement.raw:
                raise SchemaError(f"{cls.__name__}.__init__: Require(raw=True) is only valid on parameter slots")
            role = SlotRole.ITEMS if many else SlotRole.CHILD
            schema[name] = SlotSpec(
                name=name, role=role, kind=getattr(hint, "_node_kind", None), require=requirement, text_rules=False
            )
        else:
            is_text_param = contains_str_in_lazy(hint, lazy_alias)
            schema[name] = SlotSpec(
                name=name, role=SlotRole.PARAM, kind=None, require=requirement, text_rules=is_text_param
            )

    return schema


def build_binding_plan(
    format_cls: type[Target[Any]],
    node_cls: type[Node[Any]],
    *,
    option_base: type,
) -> BindingPlan:
    plan_key = node_cls
    plans = format_cls._plans
    if cached := plans.get(plan_key):
        return cached

    found = find_node_renderer(format_cls, node_cls)
    if found is None:
        raise SchemaError(
            f"{node_cls.__name__} is not supported by {format_cls.__name__}: "
            f"add @renders({format_cls.__name__}) to {node_cls.__name__} "
            f"or @renders({node_cls.__name__}) to {format_cls.__name__}"
        )

    side = RenderSide(found[0])
    method_name = found[1]
    owner = format_cls if side is RenderSide.FORMAT else node_cls
    fn = getattr(owner, method_name)

    try:
        hints = get_type_hints(fn, format=AnnFormat.FORWARDREF)
    except (NameError, TypeError, SyntaxError) as exc:
        raise SchemaError(f"{owner.__name__}.{method_name}: cannot read renderer annotations: {exc}") from exc

    allowed_slots = set(node_cls.schema)
    bindings: list[ArgBinding] = []
    required_slots: list[str] = []
    unknown: list[str] = []

    for param in parameters(fn, skip_self=True):
        if param.kind not in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD):
            raise SchemaError(
                f"{owner.__name__}.{method_name}: *args, **kwargs, and keyword-only parameters are not supported"
            )
        pname = param.name
        hint = unwrap_type_alias(hints.get(pname))
        opt_type = extract_option_type(hint, option_base) if hint is not None else None

        if opt_type is not None:
            bindings.append(ArgBinding(ArgSource.OPTION, pname, option_type=opt_type, default=param.default))
        elif pname in allowed_slots:
            bindings.append(ArgBinding(ArgSource.SLOT, pname, default=param.default))
            required_slots.append(pname)
        elif pname == "frame":
            bindings.append(ArgBinding(ArgSource.FRAME, pname))
        elif pname == "env":
            bindings.append(ArgBinding(ArgSource.ENV, pname))
        elif pname == "node":
            bindings.append(ArgBinding(ArgSource.NODE, pname))
        elif pname == "compiler":
            bindings.append(ArgBinding(ArgSource.COMPILER, pname))
        elif pname == "fmt":
            bindings.append(ArgBinding(ArgSource.FORMAT, pname))
        else:
            unknown.append(pname)

    if unknown:
        avail = ", ".join(sorted(allowed_slots)) or "<none>"
        raise SchemaError(
            f"{owner.__name__}.{method_name} requests unknown parameter(s) {', '.join(unknown)}; "
            f"{node_cls.__name__} slots are ({avail})"
        )

    required_set = set(required_slots)
    slots_to_compile = tuple(
        spec for name, spec in node_cls.schema.items() if name in required_set or spec.require is not None
    )
    schema_requirements = tuple(
        (name, spec.require) for name, spec in node_cls.schema.items() if spec.require is not None
    )

    plan = BindingPlan(
        side=side,
        method_name=method_name,
        bindings=tuple(bindings),
        required_slots=tuple(required_slots),
        slots_to_compile=slots_to_compile,
        schema_requirements=schema_requirements,
    )
    plans[plan_key] = plan
    return plan


def unwrap_type_alias(tp: Any) -> Any:
    value = getattr(tp, "__value__", None)
    return value if value is not None else tp


def contains_str_in_lazy(hint: object, lazy_alias: object) -> bool:
    origin = get_origin(hint)
    if origin is lazy_alias:
        args = get_args(hint)
        if not args:
            return False
        inner = args[0]
        if inner is str:
            return True
        if get_origin(inner) in (Union, UnionType):
            return str in get_args(inner)
        return False
    if origin in (Union, UnionType):
        return any(contains_str_in_lazy(arg, lazy_alias) for arg in get_args(hint))
    return False


def extract_option_type[T](hint: object, option_base: type[T]) -> type[T] | None:
    cls = get_origin(hint) or hint
    if isinstance(cls, type) and issubclass(cls, option_base):
        return cls
    if cls in (Union, UnionType):
        for arg in get_args(hint):
            arg_cls = get_origin(arg) or arg
            if isinstance(arg_cls, type) and issubclass(arg_cls, option_base):
                return arg_cls
    return None


def resolve_slot_kind(raw_kind: object, kind_base: type, block_cls: type) -> type[Any] | None:
    if isinstance(raw_kind, TypeVar) or raw_kind is Any or raw_kind is None:
        return None
    if isinstance(raw_kind, type) and issubclass(raw_kind, kind_base):
        return raw_kind
    if get_origin(raw_kind) in (Union, UnionType):
        union_args = get_args(raw_kind)
        if block_cls in union_args:
            return block_cls
    return None
