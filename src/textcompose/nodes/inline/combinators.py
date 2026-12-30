from collections.abc import Iterable
from string.templatelib import Template
from typing import TYPE_CHECKING, Any, Final

from magic_filter import MagicFilter

from textcompose.core.compiler.values import make_value_formatter
from textcompose.core.node import Content, Inline, Lazy, Node
from textcompose.core.runtime.frame import NONE_CONST, Const, Fn, Frame
from textcompose.nodes.inline.elements import Bold, Code
from textcompose.nodes.inline.translation import Tr

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler

_BOLD_TEMPLATE = Bold("")
_CODE_TEMPLATE = Code("")


def is_dynamic_part(part: object) -> bool:
    """Determine whether an `Opt(*parts)` item is dynamic (vs a static literal wrapper like `' ('` or `')'`)."""
    if isinstance(part, (MagicFilter, Node)) or callable(part):
        if isinstance(part, Node):
            return node_has_dynamic_source(part)
        return True
    return isinstance(part, Template)


def node_has_dynamic_source(node: Node[Any]) -> bool:
    """Return True if `node` wraps any dynamic expression or has its own conditional/control semantics."""
    if node.when is not None:
        return True
    if isinstance(node, (Opt, Tr)):
        return True
    for slot_name, spec in type(node).schema.items():
        raw = getattr(node, slot_name)
        items = raw if spec.role in ("children", "items") else (raw,)
        for item in items:
            if is_dynamic_part(item):
                return True
    # Parameterless/static styled node (e.g. `Opt(" (", Bold(F.tag), ")")`): checked recursively above.
    return False


class Opt(Node[Inline]):
    """Render all parts if at least one dynamic part has non-empty rendered output.

    A dynamic part is checked as a whole, including any static content inside it;
    individual filters within it are not checked separately. If there are no
    dynamic parts, render the static content normally. `when` independently
    guards the entire node.
    """

    def __init__(self, *parts: Content[Inline], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.parts: Final = parts

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        compiled_parts: list[tuple[Fn, bool]] = []
        has_any_dynamic = False
        for part in self.parts:
            is_dyn = is_dynamic_part(part)
            if is_dyn:
                has_any_dynamic = True
            cfn = compiler.compile_child(part, expected_kind=Inline)
            if not is_dyn and isinstance(cfn, Const) and cfn.value is None:
                continue
            compiled_parts.append((cfn, is_dyn))

        if not compiled_parts:
            return NONE_CONST
        if not has_any_dynamic:
            return compiler.compile_inline_seq(self.parts, sep="")

        parts_tuple = tuple(compiled_parts)
        join_inline = compiler.fmt.join_inline

        def opt_fn(frame: Frame) -> Any:
            any_dynamic_non_empty = False
            rendered_parts: list[Any] = []
            for pfn, is_dyn in parts_tuple:
                val = pfn(frame)
                if val is not None:
                    rendered_parts.append(val)
                    if is_dyn:
                        any_dynamic_non_empty = True
            if not any_dynamic_non_empty or not rendered_parts:
                return None
            return join_inline(rendered_parts, "")

        return compiler.fold(opt_fn, *(pfn for pfn, _ in parts_tuple))


class Join(Node[Inline]):
    """Joins only non-empty inline `parts` with `sep`."""

    def __init__(
        self,
        sep: Lazy[str],
        *parts: Content[Inline],
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.sep: Final = sep
        self.parts: Final = parts

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        return compiler.compile_inline_join(self.parts, self.sep)


def Lines(*parts: Content[Inline], when: Lazy[bool] | None = None) -> Join:
    """Tight lines inside a single paragraph separated by `'\\n'` (`Join('\\n', *parts)`)."""
    return Join("\n", *parts, when=when)


class Field(Node[Inline]):
    """Labeled key-value line: `Bold(label + sep) + (Code(value) if code else value)`.

    - An empty `value` suppresses the entire field including `label`.
    - An iterable of scalars (`list`/`tuple`/`set`, excluding `str`/`bytes`) deduplicates empty/duplicate items
      and joins them with `', '`.
    """

    def __init__(
        self,
        label: Content[Inline],
        value: Any,
        *,
        code: bool = True,
        sep: str = ": ",
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.label: Final = label
        self.value: Final = value
        self.code: Final = code
        self.sep: Final = sep

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        label_content_fn = compiler.compile_inline_seq((self.label, self.sep), sep="")
        label_fn = compiler.compile_renders(_BOLD_TEMPLATE, {"content": label_content_fn})
        join_inline = compiler.fmt.join_inline

        if isinstance(self.value, Node):
            target_node = Code(self.value) if self.code and not isinstance(self.value, Code) else self.value
            val_fn = compiler.compile_child(target_node, expected_kind=Inline)
        else:
            raw_val_fn = compiler.fmt.compile_expr(self.value, compiler)
            comma = compiler.fmt.escape(", ")
            use_code = self.code
            format_elem = make_value_formatter(compiler, expected_kind=Inline, apply_rules=True)

            if use_code:
                code_wrapper = compiler.compile_renders(
                    _CODE_TEMPLATE,
                    {"content": lambda frame: frame._slots[0]},
                )

                def render_scalar(frame: Frame, elem: Any) -> Any:
                    formatted = format_elem(elem, frame)
                    if formatted is None:
                        return None
                    return code_wrapper(frame.with_slots((formatted,)))
            else:

                def render_scalar(frame: Frame, elem: Any) -> Any:
                    return format_elem(elem, frame)

            def eval_val(frame: Frame) -> Any:
                resolved = raw_val_fn(frame)
                if resolved is None:
                    return None
                if isinstance(resolved, Node):
                    tnode = Code(resolved) if use_code and not isinstance(resolved, Code) else resolved
                    return compiler.compile_child(tnode, expected_kind=Inline)(frame)
                if isinstance(resolved, Iterable) and not isinstance(resolved, (str, bytes, bytearray, dict)):
                    seen: list[str] = []
                    pieces: list[Any] = []
                    for elem in resolved:
                        if elem is None:
                            continue
                        s = str(elem).strip() if isinstance(elem, str) else str(elem)
                        if not s or s in seen:
                            continue
                        seen.append(s)
                        rp = render_scalar(frame, elem)
                        if rp is not None:
                            pieces.append(rp)
                    if not pieces:
                        return None
                    return join_inline(pieces, comma)
                return render_scalar(frame, resolved)

            val_fn = compiler.fold(eval_val, raw_val_fn)

        def field_out(frame: Frame) -> Any:
            v_out = val_fn(frame)
            if v_out is None:
                return None
            l_out = label_fn(frame)
            if l_out is None:
                return v_out
            return join_inline([l_out, v_out], "")

        return compiler.fold(field_out, label_fn, val_fn)
