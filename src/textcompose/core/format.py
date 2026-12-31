from abc import ABC, abstractmethod
from collections.abc import Callable
from string.templatelib import Template
from typing import TYPE_CHECKING, Any, ClassVar, Literal

from magic_filter import MagicFilter

from textcompose.core.errors import ComposeError, SchemaError
from textcompose.core.node import Kind, Node
from textcompose.core.policy import DEFAULT_POLICY, Policy
from textcompose.core.registry import (
    RENDERS_KEY,
    RESOLVES_KEY,
    build_table,
    format_levels,
    lookup_by_mro,
    lookup_data_rule,
    positional_names,
    resolves,
    scan_mro,
)
from textcompose.core.runtime._internal.expressions import compile_callable, compile_magic_filter, rewrite_filter_tail
from textcompose.core.runtime.block_stream import DividerMark as DividerMark  # noqa: PLC0414
from textcompose.core.runtime.block_stream import FooterMark as FooterMark  # noqa: PLC0414
from textcompose.core.runtime.frame import Const, Fn, Frame, normalize_empty
from textcompose.core.runtime.media import detect_media_kind

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler
    from textcompose.core.schema import BindingPlan, BindingPlanKey

type DataRuleInvoker = Callable[[Any, Frame], Any]


class Target[Out](ABC):
    """Base class for output targets; renderer slots receive evaluated values or `None`."""

    parse_mode: ClassVar[str | None] = None
    accepts_html_markup: ClassVar[bool] = False
    auto_divider_before_footer: ClassVar[bool] = False
    supports_block_budget: ClassVar[bool] = False
    native_types: ClassVar[tuple[type, ...]] = ()
    default_policy: ClassVar[Policy] = DEFAULT_POLICY

    _default_instance: ClassVar[Target[Any] | None] = None
    _levels: ClassVar[tuple[Any, ...]] = ()
    _node_renders: ClassVar[dict[tuple[type, type], str]] = {}
    _data_renders: ClassVar[dict[type, str]] = {}
    _data_rule_modes: ClassVar[dict[str, Literal["val", "env", "frame"]]] = {}
    _resolves: ClassVar[dict[type, str]] = {}
    _resolves_arity: ClassVar[dict[str, int]] = {}
    _plans: ClassVar[dict[BindingPlanKey, BindingPlan]] = {}

    def __init__(self, *, policy: Policy | None = None) -> None:
        self._policy = policy if policy is not None else self.default_policy

    @property
    def policy(self) -> Policy:
        return getattr(self, "_policy", self.default_policy)

    def validate_policy(self, policy: Policy) -> None:
        """Validate target-specific policy constraints once at compile time."""
        if policy.limit_mode != "ignore" and policy.max_blocks and not self.supports_block_budget:
            raise ValueError(f"max_blocks is not supported by {type(self).__name__}")

    def apply_limits(self, result: Any, policy: Policy) -> Any:
        """Validate or truncate the evaluated intermediate representation before `pack_root`."""
        return result

    def render_html_markup(self, markup: str) -> Any:
        """Convert a trusted `__html__()` string into the target's intermediate representation."""
        return normalize_empty(markup)

    def serialize_html_fragment(self, value: Any) -> str:
        """Serialize an evaluated inline fragment into HTML markup (used by HTML template integrations)."""
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        raise ComposeError("Jinja cannot interpolate native output objects")

    def detect_media_kind(self, src: str, declared: str = "auto") -> str:
        return detect_media_kind(src, declared)

    _frame_independent_apply_limits = apply_limits

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        initialize_target_class(cls)

    def compile_expr(self, raw: Any, compiler: Compiler) -> Fn:
        """Compile a non-Node expression in the tree into a `Fn` (or `Const`) once at compile time.

        Supports `@resolves` handlers `(self, expr)` or `(self, expr, compiler)` returning `Fn`.
        """
        method_name = lookup_by_mro(self._resolves, type(raw))
        if method_name is None:
            raise ComposeError(f"{type(raw).__name__}: no @resolves handler registered on {type(self).__name__}")
        method = getattr(self, method_name)
        arity = self._resolves_arity[method_name]

        if arity == 1:
            res = method(raw)
            return res if callable(res) else Const(res)
        if arity == 2:
            res = method(raw, compiler)
            return res if callable(res) else Const(res)
        raise ComposeError(
            f"{type(self).__name__}.{method_name}: @resolves signature must take (self, expr) or (self, expr, compiler)"
        )

    def compile_option(self, option: Any, compiler: Compiler) -> Fn:
        """Bind an option once when its type has an explicit resolver."""
        method = lookup_by_mro(self._resolves, type(option))
        if option is None or method is None or method == self._resolves.get(object):
            return Const(option)
        return self.compile_expr(option, compiler)

    def resolve_expr(self, raw: Any, compiler: Compiler, frame: Frame) -> Any:
        """Resolve a dynamic non-Node expression at runtime (fallback for nested dynamic expressions)."""
        return self.compile_expr(raw, compiler)(frame)

    @resolves(object)
    def resolve_object(self, raw: Any) -> Fn:
        if callable(raw):
            return compile_callable(raw)
        return Const(raw)

    @resolves(MagicFilter)
    def resolve_magic_filter(self, flt: MagicFilter, compiler: Compiler) -> Fn:
        if rewritten := rewrite_filter_tail(flt):
            return Const(rewritten)
        return compile_magic_filter(flt, compiler.compile_raw)

    @resolves(Template)
    def resolve_tstring(self, tpl: Template, compiler: Compiler) -> Fn:
        return compiler.compile_tstring(tpl)

    def get_data_rule_invoker(self, tp: type) -> tuple[DataRuleInvoker | None, bool]:
        """Resolve a `@renders(T)` data rule for `tp` into a pre-bound `(invoker, uses_env_or_frame)`.

        Returns `(None, False)` when no rule matches `tp`.
        """
        method_name = lookup_data_rule(self._data_renders, tp)
        if method_name is None:
            return None, False
        method = getattr(self, method_name)
        mode = self._data_rule_modes[method_name]
        if mode == "val":
            return (lambda v, _f, _m=method: _m(v)), False
        if mode == "env":
            return (lambda v, f, _m=method: _m(v, f.env)), True
        if mode == "frame":
            return (lambda v, f, _m=method: _m(v, f)), True
        raise AssertionError(f"Unknown data rule mode: {mode!r}")

    def apply_data_rule(self, value: Any, frame: Frame) -> tuple[bool, Any]:
        """Look up and apply a `@renders(T)` data rule if one matches `type(value)`."""
        invoker, _ = self.get_data_rule_invoker(type(value))
        if invoker is None:
            return False, value
        return True, invoker(value, frame)

    # --- 5 Core Format Primitives (value-in, value-out) ---
    @abstractmethod
    def escape(self, text: str) -> Any:
        """Escape plain text for inline output."""

    @abstractmethod
    def escape_param(self, text: str) -> str:
        """Escape a `str` parameter (URL, attribute) for markup insertion."""

    @abstractmethod
    def join_inline(self, parts: list[Any], sep: str = "") -> Any:
        """Join non-empty inline fragments using `sep`."""

    @abstractmethod
    def join_blocks(self, blocks: list[Any]) -> Any:
        """Join non-empty normalized block outputs."""

    @abstractmethod
    def pack_root(self, value: Any, root_kind: type[Kind] | None, frame: Frame) -> Out:
        """Pack the top-level evaluated result (may be `None` if empty) into the format's output type `Out`."""

    def wrap_auto_paragraph(self, inline_value: Any) -> Any:
        """Wrap an inline value placed directly inside a block container into a Paragraph representation."""
        return inline_value

    def render_divider_block(self, node: Node[Any], *, inside_quote: bool = False) -> Any:
        """Render a normalized inter-block `Divider`."""
        return "---"

    def lower_block_to_inline(self, block_output: Any) -> Any:
        """Convert a block output into an inline fragment when `.inline()` is used."""
        return block_output


def initialize_target_class(cls: type[Target[Any]]) -> None:
    cls._levels = format_levels(cls, Target)
    cls._plans = {}

    node_renders: dict[tuple[type, type], str] = {}
    data_renders: dict[type, str] = {}
    for level, key, name in scan_mro(cls, RENDERS_KEY):
        if isinstance(key, type) and issubclass(key, Node):
            node_renders[(level, key)] = name
        elif isinstance(key, type):
            data_renders.setdefault(key, name)
    cls._node_renders = node_renders
    cls._data_renders = data_renders

    data_modes: dict[str, Literal["val", "env", "frame"]] = {}
    for method_name in set(data_renders.values()):
        fn = getattr(cls, method_name)
        pnames = positional_names(fn, skip_self=True)
        if len(pnames) == 1:
            data_modes[method_name] = "val"
        elif len(pnames) == 2 and pnames[1] == "env":
            data_modes[method_name] = "env"
        elif len(pnames) == 2 and pnames[1] == "frame":
            data_modes[method_name] = "frame"
        else:
            raise SchemaError(
                f"{cls.__name__}.{method_name}: data rule signature must be (self, value), (self, value, env), or (self, value, frame)"
            )
    cls._data_rule_modes = data_modes

    resolves_tbl = build_table(cls, RESOLVES_KEY)
    cls._resolves = resolves_tbl
    resolves_arity: dict[str, int] = {}
    for method_name in set(resolves_tbl.values()):
        fn = getattr(cls, method_name)
        pnames = positional_names(fn, skip_self=True)
        resolves_arity[method_name] = len(pnames)
    cls._resolves_arity = resolves_arity
