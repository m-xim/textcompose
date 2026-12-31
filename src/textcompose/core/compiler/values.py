from collections.abc import Callable
from dataclasses import dataclass
from string.templatelib import Interpolation, Template
from typing import TYPE_CHECKING, Any

from textcompose.core.errors import ComposeError, RenderError
from textcompose.core.format import DataRuleInvoker, Target
from textcompose.core.node import Inline, Kind, Node
from textcompose.core.registry import positional_names
from textcompose.core.runtime.frame import EMPTY_FRAME, NONE_CONST, Const, Fn, Frame, normalize_empty

if TYPE_CHECKING:
    from textcompose.core.compiler.tree import Compiler


def is_html_markup(value: object) -> bool:
    return hasattr(type(value), "__html__")


def lookup_rule(
    fmt: Target[Any],
    rules: dict[type, tuple[DataRuleInvoker | None, bool]],
    tp: type,
) -> tuple[DataRuleInvoker | None, bool]:
    if tp not in rules:
        rules[tp] = fmt.get_data_rule_invoker(tp)
    return rules[tp]


@dataclass(slots=True)
class TextFormatter:
    compiler: Compiler
    fmt: Target[Any]
    escape: Callable[[str], str]
    native_types: tuple[type, ...]
    accepts_html: bool
    expected_kind: type[Kind] | None
    has_data_rules: bool
    raw_fn: Fn
    rules: dict[type, tuple[DataRuleInvoker | None, bool]] | None = None

    def format_value(self, val: Any, frame: Frame) -> Any:
        allow_rules = self.has_data_rules
        while True:
            if val is None:
                return None
            if isinstance(val, Node):
                return self.compiler.render_live_node(val, frame, expected_kind=self.expected_kind)
            if self.native_types and isinstance(val, self.native_types):
                return val
            if is_html_markup(val):
                if not self.accepts_html:
                    raise RenderError(
                        f"HTML-protocol value cannot be rendered in {type(self.fmt).__name__}; use an HTML target or nodes.TelegramHTML(...)"
                    )
                return self.fmt.render_html_markup(val.__html__())
            if allow_rules:
                if self.rules is None:
                    self.rules = {}
                inv, _ = lookup_rule(self.fmt, self.rules, type(val))
                if inv is not None:
                    val = inv(val, frame)
                    allow_rules = False
                    continue
            return normalize_empty(self.escape(str(val)))

    def render(self, frame: Frame) -> Any:
        return self.format_value(self.raw_fn(frame), frame)


def compile_raw(compiler: Compiler, expr: Any) -> Fn:
    if isinstance(expr, Node):
        raise ComposeError(f"{type(expr).__name__}: a Node cannot be used as a raw condition or parameter")
    return compiler.fmt.compile_expr(expr, compiler)


def compile_param(compiler: Compiler, expr: Any, *, text_rules: bool = False) -> Fn:
    """Apply `@renders(T)` data rules only on `Lazy[str]` parameters receiving non-`str` values."""
    raw_fn = compile_raw(compiler, expr)
    fmt = compiler.fmt
    escape_param = fmt.escape_param
    rules: dict[type, tuple[DataRuleInvoker | None, bool]] | None = {} if (text_rules and fmt._data_renders) else None

    def render_param(frame: Frame) -> Any:
        val = raw_fn(frame)
        if isinstance(val, Node):
            raise ComposeError(f"{type(val).__name__}: parameter expression resolved to a Node, expected scalar")
        if val is not None and rules is not None and type(val) is not str:
            invoker, _ = lookup_rule(fmt, rules, type(val))
            if invoker is not None:
                result = invoker(val, frame)
                return None if result is None else escape_param(str(result))
        return escape_param(val) if isinstance(val, str) else val

    if isinstance(raw_fn, Const):
        value = raw_fn.value
        if value is not None and rules is not None and not isinstance(value, Node) and type(value) is not str:
            _, uses_context = lookup_rule(fmt, rules, type(value))
            if uses_context:
                return render_param
        return Const(render_param(EMPTY_FRAME))
    return render_param


def make_value_formatter(
    compiler: Compiler,
    *,
    expected_kind: type[Kind] | None,
    apply_rules: bool,
) -> Callable[[Any, Frame], Any]:
    fmt = compiler.fmt
    has_data_rules = apply_rules and bool(fmt._data_renders)
    return TextFormatter(
        compiler,
        fmt,
        fmt.escape,
        fmt.native_types,
        fmt.accepts_html_markup,
        expected_kind,
        has_data_rules,
        NONE_CONST,
    ).format_value


def bind_text_formatter(
    compiler: Compiler,
    raw_fn: Fn,
    *,
    expected_kind: type[Kind] | None,
    apply_rules: bool,
) -> Fn:
    fmt = compiler.fmt
    has_data_rules = apply_rules and bool(fmt._data_renders)
    if isinstance(raw_fn, Const):
        cval = raw_fn.value
        if cval is None:
            return NONE_CONST
        if type(cval) is str and not (has_data_rules and str in fmt._data_renders):
            escaped = normalize_empty(fmt.escape(cval))
            return NONE_CONST if escaped is None else Const(escaped)
        if not has_data_rules and type(cval) in (int, float, bool):
            escaped = normalize_empty(fmt.escape(str(cval)))
            return NONE_CONST if escaped is None else Const(escaped)
        if isinstance(cval, Node):
            return compiler.compile_child(cval, expected_kind=expected_kind)
        rules: dict[type, Any] | None = {} if has_data_rules else None
        uses_context = False
        if rules is not None and not isinstance(cval, fmt.native_types) and not is_html_markup(cval):
            invoker, uses_context = lookup_rule(fmt, rules, type(cval))
            if invoker is not None and not uses_context:
                result = invoker(cval, EMPTY_FRAME)
                return compiler.bind_text_formatter(Const(result), expected_kind=expected_kind, apply_rules=False)
        render = TextFormatter(
            compiler,
            fmt,
            fmt.escape,
            fmt.native_types,
            fmt.accepts_html_markup,
            expected_kind,
            has_data_rules,
            raw_fn,
            rules,
        ).render
        if uses_context:
            return render
        result = render(EMPTY_FRAME)
        return NONE_CONST if result is None else Const(result)

    return TextFormatter(
        compiler,
        fmt,
        fmt.escape,
        fmt.native_types,
        fmt.accepts_html_markup,
        expected_kind,
        has_data_rules,
        raw_fn,
    ).render


def compile_tstring(compiler: Compiler, tpl: Template) -> Fn:
    part_fns: list[Fn] = []
    fmt = compiler.fmt
    escape = fmt.escape

    for item in tpl:
        if isinstance(item, str):
            if item:
                escaped = normalize_empty(escape(item))
                if escaped is not None:
                    part_fns.append(Const(escaped))
        elif isinstance(item, Interpolation):
            raw_expr = item.value
            expr_fn = Const(raw_expr) if isinstance(raw_expr, Node) else fmt.compile_expr(raw_expr, compiler)
            if isinstance(raw_expr, Template) and item.conversion is None and not item.format_spec:
                part_fn = expr_fn
            else:
                part_fn = compile_interpolation(compiler, expr_fn, conv=item.conversion, fspec=item.format_spec)
            if not (isinstance(part_fn, Const) and part_fn.value is None):
                part_fns.append(part_fn)

    return compiler.join_inline_fns(part_fns, force_join=True)


def compile_interpolation(compiler: Compiler, expr_fn: Fn, *, conv: str | None, fspec: str) -> Fn:
    if isinstance(expr_fn, Const) and isinstance(expr_fn.value, Node):
        return compiler.compile_child(expr_fn.value, expected_kind=Inline)

    if conv is None and not fspec:
        return compiler.bind_text_formatter(expr_fn, expected_kind=Inline, apply_rules=True)

    convert = {"r": repr, "s": str, "a": ascii}.get(conv) if conv is not None else None
    if not fspec:

        def converted(frame: Frame) -> Any:
            value = expr_fn(frame)
            return (
                convert(value) if convert is not None and value is not None and not isinstance(value, Node) else value
            )

        raw_fn = compiler.fold(converted, expr_fn)
        return compiler.bind_text_formatter(raw_fn, expected_kind=Inline, apply_rules=conv is None)

    escape = compiler.fmt.escape

    def formatted(frame: Frame) -> Any:
        value = expr_fn(frame)
        if value is None:
            return None
        if isinstance(value, Node):
            return compiler.render_live_node(value, frame, expected_kind=Inline)
        if convert is not None:
            value = convert(value)
        return normalize_empty(escape(format(value, fspec)))

    return compiler.fold(formatted, expr_fn)


def compile_map(
    compiler: Compiler,
    fn: Callable[..., Any],
    *values: Any,
    call_on_empty: bool = False,
    expected_kind: type[Kind] | None = Inline,
) -> Fn:
    parameter_names = positional_names(fn)
    input_fns = tuple(compiler.compile_raw(value) for value in values)
    context_fns: list[Fn] = []
    for name in parameter_names[len(input_fns) :]:
        if name == "env":
            context_fns.append(lambda frame: frame.env)
        elif name == "frame":
            context_fns.append(lambda frame: frame)
        else:
            raise ComposeError(
                f"Compiler.map({fn!r}): extra parameter {name!r} after {len(input_fns)} value(s) "
                "must be 'env' or 'frame'"
            )
    context_getters = tuple(context_fns)

    def compute(frame: Frame) -> Any:
        args: list[Any] = []
        for get_input in input_fns:
            value = get_input(frame)
            if value is None and not call_on_empty:
                return None
            args.append(value)
        args.extend(get_context(frame) for get_context in context_getters)
        return fn(*args)

    raw_fn = compute if context_getters else compiler.fold(compute, *input_fns)
    return compiler.bind_text_formatter(raw_fn, expected_kind=expected_kind, apply_rules=True)
