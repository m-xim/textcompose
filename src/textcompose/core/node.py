from collections.abc import Callable, Sequence
from datetime import date, datetime
from decimal import Decimal
from string.templatelib import Template
from types import GenericAlias, get_original_bases
from typing import TYPE_CHECKING, Any, ClassVar, Final, Self, TypeGuard, TypeVar, get_args, get_origin, overload

from magic_filter import MagicFilter

from textcompose.core.errors import SchemaError
from textcompose.core.registry import RENDERS_KEY, scan_mro
from textcompose.core.schema import SlotSpec, extract_node_schema


def clone_node[T](node: T, **updates: Any) -> T:
    clone: Any = object.__new__(type(node))
    clone.__dict__.update(node.__dict__)
    clone.__dict__.pop("_renderer_cache", None)
    clone.__dict__.pop("_renderer_cache_generation", None)
    clone.__dict__.update(updates)
    return clone


def initialize_node_class(cls: type[Node[Any]]) -> None:
    for base in get_original_bases(cls):
        if base is Node:
            raise SchemaError(f"{cls.__name__} must parameterize Node with a Kind (e.g. Node[Inline], Node[Block])")
        origin = get_origin(base)
        if isinstance(origin, type) and issubclass(origin, Node):
            args = get_args(base)
            if args:
                arg = args[0]
                if isinstance(arg, TypeVar):
                    default = getattr(arg, "__default__", None)
                    cls._node_kind = default if (isinstance(default, type) and issubclass(default, Kind)) else None
                elif isinstance(arg, type) and issubclass(arg, Kind):
                    cls._node_kind = arg
                else:
                    raise SchemaError(f"Invalid kind {arg!r} for {cls.__name__}: expected a subclass of Kind")

    cls._renders = {(level, key): name for level, key, name in scan_mro(cls, RENDERS_KEY)}
    if cls._renders:
        from textcompose.core.format import Target

        for owner_level, key in cls._renders:
            key_cls = get_origin(key) or key
            if isinstance(key_cls, type) and issubclass(key_cls, Node):
                raise SchemaError(
                    f"{owner_level.__name__}: @renders({key_cls.__name__}) — a Node renders for Formats, not other Nodes"
                )
            if not (isinstance(key_cls, type) and issubclass(key_cls, Target)):
                key_name = getattr(key, "__name__", repr(key))
                raise SchemaError(f"{owner_level.__name__}: @renders({key_name}) in a Node must target a Format class")

    if "__init__" in vars(cls):
        cls.schema = extract_node_schema(
            cls,
            content_alias=Content,
            items_alias=Items,
            lazy_alias=Lazy,
            kind_base=Kind,
            block_cls=Block,
            node_base=Node,
        )


def add_nodes(left: Any, right: Any) -> Node[Any]:
    from textcompose.core.structure import infer_structural_kinds
    from textcompose.nodes.control import Group

    if any(Block in infer_structural_kinds(value) for value in (left, right)):
        return Group(left, right)

    def parts(value: Any) -> tuple[Any, ...]:
        if (
            type(value) is Group
            and getattr(value, "_addition_group", False)
            and value.when is None
            and not value._options
            and value._kind_override is None
        ):
            return value.children
        return (value,)

    result = Group(*parts(left), *parts(right))
    result._addition_group = True
    return result


if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler
    from textcompose.core.format import Target
    from textcompose.core.runtime.frame import Fn, Frame


class Kind:
    """Base marker for structural node kinds (`Inline`, `Block`, or custom kinds like `TableRow`)."""


class Inline(Kind):
    """Inline rich-text flow kind."""


class Block(Kind):
    """Block-level document element kind."""


type Scalar = str | int | float | Decimal | date | datetime | Template | MagicFilter | Callable[..., Any] | None
type Lazy[T] = T | MagicFilter | Callable[..., T]


class Option[N_contra]:
    """Contravariant base class for typed target-specific node options (`opts=` or `node @ opt`)."""

    target: ClassVar[type[Any] | None] = None
    __slots__ = ("__weakref__",)

    def __init_subclass__(cls, *, target: type[Any] | None = None, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if target is not None:
            cls.target = target


type NodeOpts[N] = Option[N] | Sequence[Option[N]] | None


def normalize_options(opts: Any) -> tuple[Option[Any], ...]:
    if opts is None:
        return ()
    if isinstance(opts, Option):
        return (opts,)
    if isinstance(opts, (tuple, list)):
        return tuple(opts)
    raise TypeError(f"Expected Option or sequence of Options, got {type(opts).__name__}")


def _format_option_repr(opt: Option[Any]) -> str:
    target = getattr(opt, "target", None)
    rendered = repr(opt)
    if target is not None and not rendered.startswith(f"{target.__name__}."):
        return f"{target.__name__}.{rendered}"
    return rendered


class KindAlias(GenericAlias):
    """Generic alias enabling `List[Inline](...)` / `Section[Inline](...)` / `Math[Block](...)`."""

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        origin: Any = self.__origin__
        inst = origin(*args, **kwargs)
        inst._kind_override = self.__args__[0]
        return inst


class Node[K: Kind]:
    """Base class for all declarative nodes in a document tree."""

    _node_kind: ClassVar[type[Kind] | None] = None
    schema: ClassVar[dict[str, SlotSpec]] = {}
    _renders: ClassVar[dict[tuple[type, Any], str]] = {}
    _dual_kind: ClassVar[bool] = False

    _kind_override: type[Kind] | None = None
    _options: tuple[Option[Any], ...] = ()

    def __init__(self, *, when: Lazy[bool] | None = None, opts: NodeOpts[Any] = None) -> None:
        self.when: Final = when
        self._options = normalize_options(opts)

    def __init_subclass__(cls, *, dual_kind: bool = False, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if dual_kind:
            cls._dual_kind = True

        initialize_node_class(cls)

    def __class_getitem__(cls, item: Any) -> Any:
        if cls._dual_kind and isinstance(item, type) and issubclass(item, Kind):
            return KindAlias(cls, (item,))
        return super().__class_getitem__(item)  # type: ignore[misc]

    @property
    def effective_kind(self) -> type[Kind] | None:
        """Concrete kind of this node instance (`_kind_override` takes precedence over class `_node_kind`)."""
        return self._kind_override if self._kind_override is not None else type(self)._node_kind

    def require_context(self, compiler: Compiler) -> Compiler:
        """Select the compiler context used to prepare fields marked with Require."""
        return compiler

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        """Compile this node's declared renderer into a `Fn = Callable[[Frame], Any]`.

        Custom extensions do NOT need to implement `compile`:
        - Declarative nodes simply declare `__init__` fields and `@renders(Format)` methods.
        - Dynamic extensions can implement `compile(self, compiler)` (e.g. via `compiler.map(...)`).
        """
        return compiler.renders(self, required_slots)

    def __matmul__(self, opts: Option[Self] | Sequence[Option[Self]]) -> Self:
        """Return a new node with target-specific typed `Option` instances attached (`node @ opt`)."""
        added = normalize_options(opts)
        if not added:
            return self
        return clone_node(self, _options=(*self._options, *added))

    def with_kind(self, kind: type[Kind]) -> Self:
        """Return this node with the requested structural kind."""
        if self.effective_kind is kind:
            return self
        return clone_node(self, _kind_override=kind)

    def inline(self) -> Node[Inline]:
        """Lower a block node into an `Inline` rich-text stream joined by newlines, preserving inner styles."""
        node = self.with_kind(Inline)
        if not is_inline_node(node):
            raise TypeError("Failed to set the inline node kind")
        return node

    def as_(self, fmt: type[Target[str]] | Target[str]) -> AsFormat:
        """Render this subtree using a string target and embed as plain text."""
        return AsFormat(self, fmt)

    def __and__(self, condition: Any) -> Node[Any]:
        # Importing control nodes at module load would cycle back through Node.
        from textcompose.nodes.control import If

        return If(condition, self)

    # --- Composition and fallback operators ---
    def __add__(self, other: Content[Any]) -> Node[Any]:
        return add_nodes(self, other)

    def __radd__(self, other: Content[Any]) -> Node[Any]:
        return add_nodes(other, self)

    def __or__[T: Kind](self: Node[T], other: Content[T]) -> Or[T]:
        left = self.choices if isinstance(self, Or) and self.when is None and not self._options else (self,)
        right = other.choices if isinstance(other, Or) and other.when is None and not other._options else (other,)
        return Or(*left, *right)

    def __ror__[T: Kind](self: Node[T], other: Content[T]) -> Or[T]:
        left = other.choices if isinstance(other, Or) and other.when is None and not other._options else (other,)
        right = self.choices if isinstance(self, Or) and self.when is None and not self._options else (self,)
        return Or(*left, *right)

    # --- Convenience `.render(...)` entrypoint ---
    @overload
    def render(
        self,
        data: Any = None,
        target: None = None,
        *,
        cache: bool = False,
        draft: bool = False,
        **env: Any,
    ) -> str: ...

    @overload
    def render[Out](
        self,
        data: Any = None,
        target: type[Target[Out]] | Target[Out] = ...,
        *,
        cache: bool = False,
        draft: bool = False,
        **env: Any,
    ) -> Out: ...

    @overload
    def render(
        self,
        data: Any = None,
        target: str = ...,
        *,
        cache: bool = False,
        draft: bool = False,
        **env: Any,
    ) -> str: ...

    def render(
        self,
        data: Any = None,
        target: Any = None,
        *,
        cache: bool = False,
        draft: bool = False,
        **env: Any,
    ) -> Any:
        # Node.render is the convenience entry point; importing the public API here avoids a module cycle.
        from textcompose.api import render as render_node

        return render_node(self, data, target=target, cache=cache, draft=draft, **env)

    def __repr__(self) -> str:
        public = {k: v for k, v in vars(self).items() if not k.startswith("_") and (k != "when" or v is not None)}
        parts = [f"{k}={v!r}" for k, v in public.items()]
        if self._options:
            opts_repr = ", ".join(_format_option_repr(opt) for opt in self._options)
            parts.append(f"opts=({opts_repr})")
        return f"{type(self).__name__}({', '.join(parts)})"


def is_inline_node(node: Node[Any]) -> TypeGuard[Node[Inline]]:
    return node.effective_kind is Inline


type Content[K: Kind] = Scalar | Node[K] | list[Any] | tuple[Any, ...] | dict[Any, Any]
type BlockContent = Content[Block | Inline]
type Items[K: Kind] = Content[K]


class Container[K: Kind, ChildK: Kind = Block | Inline](Node[K]):
    """Mixin/base for block containers supporting dual `Box(a, b)` and `Box(param=1)[a, b]` syntax.

    Writes children into the exact same tuple attribute (`_children_attr`, default `"children"`),
    and rejects passing children in both `()` and `[]` simultaneously.
    """

    _children_attr: ClassVar[str] = "children"

    def __getitem__(self, items: Content[ChildK] | tuple[Content[ChildK], ...]) -> Self:
        body = items if isinstance(items, tuple) else (items,)
        existing: tuple[Any, ...] = getattr(self, self._children_attr)
        if existing:
            raise TypeError(f"{type(self).__name__}: cannot pass children in both (...) and [...]")
        return clone_node(self, **{self._children_attr: body})


class Or[K: Kind](Node[K]):
    """Short-circuit fallback (`a | b`): evaluates choices left-to-right until one is non-empty."""

    def __init__(self, *choices: Content[K], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        flat: list[Content[K]] = []
        for choice in choices:
            if isinstance(choice, Or) and choice.when is None and not choice._options:
                flat.extend(choice.choices)
            else:
                flat.append(choice)
        self.choices: Final = tuple(flat)

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        # Runtime constants are imported lazily because the frame module depends on node contracts.
        from textcompose.core.runtime.frame import NONE_CONST, Const

        choice_fns: list[Fn] = []
        for choice in self.choices:
            cfn = compiler.compile_child(choice, expected_kind=None)
            if isinstance(cfn, Const):
                if cfn.value is None:
                    continue
                if not choice_fns:
                    return cfn
                choice_fns.append(cfn)
                break
            choice_fns.append(cfn)

        if not choice_fns:
            return NONE_CONST
        if len(choice_fns) == 1:
            return choice_fns[0]
        fns_tuple = tuple(choice_fns)

        def or_eval(frame: Frame) -> Any:
            for fn in fns_tuple:
                res = fn(frame)
                if res is not None:
                    return res
            return None

        return or_eval


class AsFormat(Node[Inline]):
    """Adapter produced by `node.as_(StringFormat)` rendering subtree to a string and embedding it as plain text."""

    def __init__(
        self,
        target: Node[Any],
        fmt: Any,
        *,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.target: Final = target
        self.fmt: Final = fmt

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        return compiler.compile_in_subformat(self.target, self.fmt)
