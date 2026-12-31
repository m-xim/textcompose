from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from inspect import signature
from string.templatelib import Template
from types import FunctionType
from typing import Any

from textcompose.core.code_tools import (
    ExprStmt,
    FunctionBuilder,
    If,
    Var,
    assign,
    ret,
)
from textcompose.core.compiler import binding, closures
from textcompose.core.compiler import required as required_compilation
from textcompose.core.compiler import values as value_compilation
from textcompose.core.compiler.slots import compile_slot
from textcompose.core.errors import ComposeError, RenderError
from textcompose.core.format import Target
from textcompose.core.node import Block, Inline, Kind, Node
from textcompose.core.policy import LimitMode, NestingAction, Policy
from textcompose.core.runtime import block_stream
from textcompose.core.runtime.block_stream import DividerMark, FooterMark
from textcompose.core.runtime.frame import NONE_CONST, Const, Fn, Frame, normalize_empty
from textcompose.core.schema import BindingPlan
from textcompose.core.structure import infer_node_kinds, root_kind_of, structural_node

_ROOT_MARKS = (DividerMark, FooterMark)


def _build_root_template(*, has_apply_limits: bool, has_check_limits: bool) -> tuple[Any, str]:
    fb = FunctionBuilder(name="_tc_render_root", params=("frame",))
    frame_v = Var("frame")
    val_v = Var("val")
    res_v = Var("result")

    fb.add(assign("val", Var("_c_body").call(frame_v)))
    fb.add(
        If(
            Var("_c_isinstance").call(val_v, Var("_c_marks")),
            (
                assign("normalized", Var("_c_norm_stream").call(Var("[val]"))),
                assign("val", Var("(_j(normalized) if normalized else None)")),
            ),
        )
    )
    if has_apply_limits:
        fb.add(assign("val", Var("_c_apply_limits").call(val_v, Var("_c_policy"))))
    fb.add(assign("result", Var("_c_pack_root").call(val_v, Var("_c_root_kind"), frame_v)))
    if has_check_limits:
        fb.add(ExprStmt(Var("_c_check_limits").call(res_v)))
    fb.add(ret(res_v))

    return fb.build_code(filename_prefix="<textcompose:root>")


_ROOT_TEMPLATES: dict[tuple[bool, bool], tuple[Any, str]] = {
    (False, False): _build_root_template(has_apply_limits=False, has_check_limits=False),
    (True, False): _build_root_template(has_apply_limits=True, has_check_limits=False),
    (False, True): _build_root_template(has_apply_limits=False, has_check_limits=True),
    (True, True): _build_root_template(has_apply_limits=True, has_check_limits=True),
}


def annotate_node_error(exc: Exception, node_name: str) -> None:
    if isinstance(exc, ComposeError):
        exc.add_note(f"in {node_name}")
    else:
        wrapped = RenderError(f"{type(exc).__name__}: {exc}")
        wrapped.add_note(f"in {node_name}")
        raise wrapped from exc


def prepare_node_requirements(
    compiler: Compiler, node: Node[Any]
) -> tuple[dict[str, Fn] | None, Callable[[Fn], Fn] | None]:
    requirements = [spec for spec in type(node).schema.values() if spec.require is not None]
    if not requirements:
        return None, None
    specs = [(spec, compile_slot(compiler, node, spec)) for spec in requirements]
    slots, wrap, _ = required_compilation.prepare(specs)
    return slots, wrap


@dataclass(slots=True)
class GuardedNode:
    node_name: str
    body: Fn
    condition: Fn | None
    normalize: bool = False

    def render(self, frame: Frame) -> Any:
        try:
            if self.condition is not None and not self.condition(frame):
                return None
            out = self.body(frame)
            return normalize_empty(out) if self.normalize else out
        except Exception as exc:
            annotate_node_error(exc, self.node_name)
            raise


class Compiler:
    __slots__ = (
        "__weakref__",
        "_inside_quote",
        "ancestors",
        "fmt",
        "inline_mode",
        "policy",
    )

    def __init__(
        self,
        fmt: Target[Any],
        *,
        policy: Policy | None = None,
        ancestors: tuple[type[Node[Any]], ...] = (),
        inside_quote: bool = False,
        inline_mode: bool = False,
    ) -> None:
        self.fmt = fmt
        self.policy = policy if policy is not None else fmt.policy
        if not ancestors:
            fmt.validate_policy(self.policy)
        self.ancestors = ancestors
        self._inside_quote = inside_quote
        self.inline_mode = inline_mode

    @property
    def inside_quote(self) -> bool:
        return self._inside_quote or any(cls.__name__ == "Quote" for cls in self.ancestors)

    def with_context(
        self,
        *,
        ancestors: tuple[type[Node[Any]], ...] | None = None,
        inside_quote: bool | None = None,
        inline_mode: bool | None = None,
    ) -> Compiler:
        return Compiler(
            self.fmt,
            policy=self.policy,
            ancestors=self.ancestors if ancestors is None else ancestors,
            inside_quote=self._inside_quote if inside_quote is None else inside_quote,
            inline_mode=self.inline_mode if inline_mode is None else inline_mode,
        )

    fold = staticmethod(closures.fold)
    transform = staticmethod(closures.transform)
    normalize_block_stream = staticmethod(block_stream.normalize_block_stream)

    def map(
        self,
        fn: Callable[..., Any],
        *values: Any,
        call_on_empty: bool = False,
        expected_kind: type[Kind] | None = Inline,
    ) -> Fn:
        """Bind raw inputs to `fn` (optionally requesting trailing `env`/`frame`); skip `None` unless `call_on_empty`."""
        return value_compilation.compile_map(
            self, fn, *values, call_on_empty=call_on_empty, expected_kind=expected_kind
        )

    @staticmethod
    def find_option[T](
        node: Node[Any],
        opt_type: type[T] | None,
        target: type[Target[Any]] | None = None,
    ) -> T | None:
        if opt_type is None or not node._options:
            return None
        if target is None:
            for opt in reversed(node._options):
                if isinstance(opt, opt_type):
                    return opt
            return None

        mro = target.__mro__
        best: Any = None
        best_rank: int | None = None
        for opt in reversed(node._options):
            if not isinstance(opt, opt_type):
                continue
            opt_target = getattr(opt, "target", None)
            if opt_target is None:
                rank = len(mro)
            elif issubclass(target, opt_target):
                rank = mro.index(opt_target)
            else:
                continue
            if best_rank is None or rank < best_rank:
                best = opt
                best_rank = rank
                if rank == 0:
                    break
        return best

    def compile_root(self, root: Any) -> Fn:
        root_kind = root_kind_of(root)
        body_fn = self.compile_child(root, expected_kind=root_kind)

        fmt = self.fmt
        pack_root = fmt.pack_root
        apply_limits = fmt.apply_limits
        policy = self.policy
        pack_impl = getattr(pack_root, "__func__", None)
        limit_impl = getattr(apply_limits, "__func__", None)
        is_standard_limit = limit_impl is not None and limit_impl is getattr(
            type(fmt), "_frame_independent_apply_limits", None
        )
        has_budget = policy.limit_mode != LimitMode.IGNORE and bool(policy.max_chars or policy.max_blocks)
        has_apply_limits = has_budget or not is_standard_limit
        has_check_limits = policy.limit_mode != LimitMode.IGNORE and bool(policy.limits)

        ns: dict[str, Any] = {
            "_c_body": body_fn,
            "_c_isinstance": isinstance,
            "_c_marks": _ROOT_MARKS,
            "_c_norm_stream": self.normalize_block_stream,
            "_j": fmt.join_blocks,
            "_c_pack_root": pack_root,
            "_c_root_kind": root_kind,
        }
        if has_apply_limits:
            ns["_c_apply_limits"] = apply_limits
            ns["_c_policy"] = policy
        if has_check_limits:
            ns["_c_check_limits"] = policy.check_limits
        fn_code, source = _ROOT_TEMPLATES[(has_apply_limits, has_check_limits)]

        root_fn: Any = FunctionType(fn_code, ns)
        root_fn.__tc_source__ = source

        # Only fold root packing when both `pack_root` and `apply_limits` declare frame independence.
        if (
            pack_impl is not None
            and pack_impl is getattr(type(fmt), "_frame_independent_pack_root", None)
            and is_standard_limit
        ):
            return self.fold(root_fn, body_fn)
        return root_fn

    def compile_child(
        self,
        item: Any,
        *,
        expected_kind: type[Kind] | None,
        slot_name: str | None = None,
    ) -> Fn:
        if item is None:
            return NONE_CONST
        item = structural_node(item)

        needs_paragraph = expected_kind is Block and not self.inline_mode

        if isinstance(item, Node):
            child_kinds = infer_node_kinds(item)
            try:
                self.check_kind_compatibility(item, expected_kind, child_kinds)
            except ComposeError as exc:
                if slot_name is None:
                    raise
                raise ComposeError(f"slot {slot_name!r}: {exc}") from None
            child_fn = self.compile_node(item)
            if self.inline_mode and expected_kind is Block and Block in child_kinds:
                child_fn = closures.wrap_non_none(child_fn, self.fmt.lower_block_to_inline)
            needs_paragraph = needs_paragraph and child_kinds == {Inline}
        elif isinstance(item, Template):
            child_fn = self.fmt.compile_expr(item, self)
        else:
            child_fn = self.bind_text_formatter(
                self.fmt.compile_expr(item, self), expected_kind=expected_kind, apply_rules=True
            )

        if needs_paragraph:
            return closures.wrap_non_none(child_fn, self.fmt.wrap_auto_paragraph)
        return child_fn

    def render_live_node(self, node: Node[Any], frame: Frame, *, expected_kind: type[Kind] | None) -> Any:
        return self.compile_child(node, expected_kind=expected_kind)(frame)

    def check_kind_compatibility(
        self,
        child: Node[Any],
        expected_kind: type[Kind] | None,
        child_kinds: set[type[Kind]] | None = None,
    ) -> None:
        if expected_kind is None or expected_kind is Block:
            return
        kinds = infer_node_kinds(child) if child_kinds is None else child_kinds
        for kind in kinds:
            if issubclass(kind, expected_kind):
                continue
            details = f"{type(child).__name__} has kind {kind.__name__}"
            if expected_kind is Inline:
                raise ComposeError(
                    f"{details} and cannot be placed inside an Inline slot "
                    "(use `.inline()` if lowering to inline text is intended)"
                )
            raise ComposeError(f"{details}, expected {expected_kind.__name__}")

    def compile_node(self, node: Node[Any]) -> Fn:
        node_name = type(node).__name__
        try:
            when_fn = self.compile_raw(node.when) if node.when is not None else None
            action = self.policy.check_nesting(self.ancestors, node)
            lower_block = node._kind_override is Inline and type(node)._node_kind is Block
            needs_normalize = False
            if action == NestingAction.COERCE:
                slots, wrap_required = prepare_node_requirements(self, node)
                body_fn = self.policy.compile_coerced_node(node, self, slots)
                if isinstance(body_fn, Const):
                    body_fn = self.normalize_fn(body_fn)
                else:
                    needs_normalize = True
                if wrap_required is not None:
                    body_fn = wrap_required(self.normalize_fn(body_fn) if needs_normalize else body_fn)
                    needs_normalize = False
            else:
                child_compiler = self.with_context(
                    ancestors=(*self.ancestors, type(node)),
                    inline_mode=self.inline_mode or node._kind_override is Inline,
                )
                custom = type(node).compile is not Node.compile
                slots, wrap_required = (
                    prepare_node_requirements(node.require_context(child_compiler), node) if custom else (None, None)
                )
                if slots is not None:
                    try:
                        custom_fn = node.compile(child_compiler, slots)
                    except TypeError as exc:
                        try:
                            signature(node.compile).bind(child_compiler, slots)
                        except TypeError:
                            raise ComposeError(
                                f"{node_name}.compile must accept (compiler, required_slots) when using Require"
                            ) from exc
                        raise
                else:
                    custom_fn = node.compile(child_compiler)
                if not custom:
                    body_fn = custom_fn
                elif isinstance(custom_fn, Const):
                    body_fn = self.normalize_fn(custom_fn)
                else:
                    body_fn = custom_fn
                    needs_normalize = True
                if wrap_required is not None:
                    body_fn = wrap_required(self.normalize_fn(body_fn) if needs_normalize else body_fn)
                    needs_normalize = False

            if lower_block:
                if needs_normalize:
                    body_fn = self.normalize_fn(body_fn)
                    needs_normalize = False
                lower = self.fmt.lower_block_to_inline
                body_fn = closures.wrap_non_none(body_fn, lambda value: normalize_empty(lower(value)))

            # Validate and compile the body even when a constant condition hides it.
            if isinstance(when_fn, Const) and not when_fn.value:
                result: Fn = NONE_CONST
            else:
                condition = None if isinstance(when_fn, Const) else when_fn
                if condition is None and isinstance(body_fn, Const):
                    result = body_fn
                else:
                    result = GuardedNode(node_name, body_fn, condition, normalize=needs_normalize).render

        except Exception as exc:
            annotate_node_error(exc, node_name)
            raise
        else:
            return result

    @staticmethod
    def normalize_fn(fn: Fn) -> Fn:
        if isinstance(fn, Const):
            norm = normalize_empty(fn.value)
            return NONE_CONST if norm is None else Const(norm)
        return lambda frame: normalize_empty(fn(frame))

    def renders(self, node: Node[Any], required_slots: dict[str, Fn] | None = None) -> Fn:
        return binding.renders(self, node, required_slots)

    def compile_renders(
        self,
        node: Node[Any],
        slot_fns: dict[str, Fn],
        *,
        plan: BindingPlan | None = None,
        required: Iterable[str] = (),
    ) -> Fn:
        return binding.bind_renderer(self, node, slot_fns, plan=plan, required=required)

    def compile_children(
        self,
        items: tuple[Any, ...] | list[Any],
        *,
        expected_kind: type[Kind] | None,
    ) -> list[Fn]:
        fns: list[Fn] = []
        for item in items:
            fn = self.compile_child(item, expected_kind=expected_kind)
            if isinstance(fn, Const) and fn.value is None:
                continue
            fns.append(fn)
        return fns

    def compile_inline_seq(
        self, items: tuple[Any, ...] | list[Any], *, sep: str = "", expected_kind: type[Kind] | None = Inline
    ) -> Fn:
        return self.join_inline_fns(self.compile_children(items, expected_kind=expected_kind), sep=sep)

    def compile_inline_join(self, items: tuple[Any, ...], sep: Any, *, expected_kind: type[Kind] | None = Inline) -> Fn:
        sep_fn = self.compile_raw(sep)
        if isinstance(sep_fn, Const):
            separator = self.fmt.escape(str(sep_fn.value)) if sep_fn.value is not None and sep_fn.value != "" else ""
            return self.compile_inline_seq(items, sep=separator, expected_kind=expected_kind)
        children = self.compile_children(items, expected_kind=expected_kind)
        if not children:
            return NONE_CONST
        if len(children) == 1:
            return children[0]
        children_tuple = tuple(children)
        escape = self.fmt.escape
        join_inline = self.fmt.join_inline

        def joined(frame: Frame) -> Any:
            values = [value for child in children_tuple if (value := child(frame)) is not None]
            if not values:
                return None
            if len(values) == 1:
                return values[0]
            separator = sep_fn(frame)
            escaped_sep = escape(str(separator)) if separator is not None and separator != "" else ""
            return normalize_empty(join_inline(values, escaped_sep))

        return joined

    def join_inline_fns(self, fns: list[Fn], *, sep: str = "", force_join: bool = False) -> Fn:
        return closures.join_inline(fns, self.fmt.join_inline, sep=sep, force_join=force_join)

    def compile_block_seq(
        self,
        items: tuple[Any, ...] | list[Any],
        *,
        expected_kind: type[Kind] | None = Block,
    ) -> Fn:
        if self.inline_mode:
            return self.compile_inline_seq(items, sep="\n", expected_kind=expected_kind)

        fns = self.compile_children(items, expected_kind=expected_kind)
        if not fns:
            return NONE_CONST
        render_blocks = closures.join_blocks(
            fns,
            self.fmt.join_blocks,
            self.normalize_block_stream,
            has_native=bool(self.fmt.native_types),
        )
        return self.fold(render_blocks, *fns)

    def compile_raw(self, expr: Any) -> Fn:
        return value_compilation.compile_raw(self, expr)

    def compile_param(self, expr: Any, *, text_rules: bool = False) -> Fn:
        return value_compilation.compile_param(self, expr, text_rules=text_rules)

    def bind_text_formatter(
        self,
        raw_fn: Fn,
        *,
        expected_kind: type[Kind] | None,
        apply_rules: bool,
    ) -> Fn:
        return value_compilation.bind_text_formatter(self, raw_fn, expected_kind=expected_kind, apply_rules=apply_rules)

    def compile_tstring(self, tpl: Template) -> Fn:
        return value_compilation.compile_tstring(self, tpl)

    def compile_in_subformat(
        self,
        target: Node[Any],
        sub_fmt_or_cls: type[Target[str]] | Target[str],
    ) -> Fn:
        sub_fmt = sub_fmt_or_cls() if isinstance(sub_fmt_or_cls, type) else sub_fmt_or_cls
        sub_root_fn = Compiler(sub_fmt).compile_root(target)
        escape = self.fmt.escape

        def sub_eval(frame: Frame) -> Any:
            sub_out = sub_root_fn(replace(frame, target=type(sub_fmt), format=sub_fmt))
            if not isinstance(sub_out, str):
                raise ComposeError(
                    f".as_({type(sub_fmt).__name__}) must use a string Format[str], got {type(sub_out).__name__}"
                )
            if not sub_out:
                return None
            return normalize_empty(escape(sub_out))

        return self.fold(sub_eval, sub_root_fn)
