from annotationlib import Format as AnnFormat
from collections.abc import Callable
from enum import Enum
from inspect import Parameter, signature
from itertools import product
from types import get_original_bases
from typing import Any, Literal, get_args, get_origin

from textcompose.core.errors import ComposeError, SchemaError

__all__ = ["renders", "resolves"]

POSITIONAL_KINDS = (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD)
BUILTIN_SCALARS = (int, float, str)

RENDERS_KEY = "_tc_renders"
RESOLVES_KEY = "_tc_resolves"


def attach_marker[F: Callable[..., Any]](attr: str, keys: tuple[Any, ...]) -> Callable[[F], F]:
    if not keys or not all(isinstance(k, type) or isinstance(get_origin(k), type) for k in keys):
        raise SchemaError(f"Decorator expects classes (or parameterized generics like Target[str]), got {keys!r}")

    def decorator(fn: F) -> F:
        existing: set[Any] = getattr(fn, attr, set())
        setattr(fn, attr, existing | set(keys))
        return fn

    return decorator


def renders[F: Callable[..., Any]](*keys: Any) -> Callable[[F], F]:
    return attach_marker(RENDERS_KEY, keys)


def resolves[F: Callable[..., Any]](*keys: Any) -> Callable[[F], F]:
    return attach_marker(RESOLVES_KEY, keys)


def parameters(fn: Callable[..., Any], *, skip_self: bool = False) -> list[Parameter]:
    # FORWARDREF (PEP 649) allows inspecting signatures whose types live under TYPE_CHECKING.
    try:
        params = list(signature(fn, annotation_format=AnnFormat.FORWARDREF).parameters.values())
    except (ValueError, TypeError) as exc:
        raise ComposeError(f"{fn!r}: signature is unavailable") from exc
    return params[1:] if skip_self else params


def positional_names(fn: Callable[..., Any], *, skip_self: bool = False) -> tuple[str, ...]:
    names: list[str] = []
    for param in parameters(fn, skip_self=skip_self):
        if param.kind not in POSITIONAL_KINDS:
            qual = getattr(fn, "__qualname__", repr(fn))
            raise ComposeError(f"{qual}: *args, **kwargs, and keyword-only parameters are not supported")
        names.append(param.name)
    return tuple(names)


def scan_mro(cls: type, attr: str) -> list[tuple[type, Any, str]]:
    entries: list[tuple[type, Any, str]] = []
    for level in cls.__mro__:
        seen_in_level: set[Any] = set()
        for name, member in vars(level).items():
            for key in getattr(member, attr, ()):
                if key in seen_in_level:
                    key_name = getattr(key, "__name__", repr(key))
                    raise SchemaError(f"Duplicate key {key_name} in {level.__name__}.{name}")
                seen_in_level.add(key)
                entries.append((level, key, name))
    return entries


def build_table(cls: type, attr: str) -> dict[type, str]:
    table: dict[type, str] = {}
    for _, key, name in scan_mro(cls, attr):
        if isinstance(key, type):
            table.setdefault(key, name)
    return table


def format_levels(cls: type, generic_root: type) -> tuple[Any, ...]:
    """Interleave `cls.__mro__` with parameterized generic bases such as `Target[str]`."""
    type_map: dict[Any, Any] = {}
    for level in cls.__mro__:
        for base in get_original_bases(level):
            origin = get_origin(base)
            if origin is None:
                continue
            params = getattr(origin, "__type_params__", ())
            for param, arg in zip(params, get_args(base), strict=False):
                type_map[param] = type_map.get(arg, arg)

    levels: list[Any] = []
    for level in cls.__mro__:
        levels.append(level)
        for base in get_original_bases(level):
            if get_origin(base) is generic_root:
                args = tuple(type_map.get(arg, arg) for arg in get_args(base))
                specialized = generic_root[*args] if args else base
                if specialized not in levels:
                    levels.append(specialized)
    return tuple(levels)


def lookup_by_mro[V](table: dict[type, V], tp: type) -> V | None:
    if tp in table:
        return table[tp]
    for base in tp.__mro__:
        if base in table:
            return table[base]
    return None


def lookup_data_rule[V](table: dict[type, V], tp: type) -> V | None:
    """Match runtime value types while keeping `str`/`bool` exact and `Enum` ahead of scalar bases."""
    if tp is str or tp is bool:
        return table.get(tp)
    if not table:
        return None
    if tp in table:
        return table[tp]

    deferred_scalars: list[type] = []
    has_object = False
    for base in tp.__mro__[1:]:
        if base is object:
            has_object = True
        elif base in BUILTIN_SCALARS and issubclass(tp, Enum):
            deferred_scalars.append(base)
        elif base in table:
            return table[base]

    for base in deferred_scalars:
        if base in table:
            return table[base]
    if has_object and object in table:
        return table[object]
    return None


def find_node_renderer(
    format_cls: type,
    node_cls: type,
) -> tuple[Literal["format", "node"], str] | None:
    """Target MRO takes outer priority (subclass overrides); Node MRO takes inner priority."""
    fmt_renders: dict[tuple[Any, Any], str] = getattr(format_cls, "_node_renders", {})
    node_renders: dict[tuple[Any, Any], str] = getattr(node_cls, "_renders", {})
    levels: tuple[Any, ...] = getattr(format_cls, "_levels", format_cls.__mro__)

    for fmt_level, node_level in product(levels, node_cls.__mro__):
        if name := fmt_renders.get((fmt_level, node_level)):
            return "format", name
        if name := node_renders.get((node_level, fmt_level)):
            return "node", name
    return None
