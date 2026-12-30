from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any, Final, Literal, Self

from textcompose.core.errors import ComposeError
from textcompose.core.node import Block, Content, Inline, Lazy, Node, clone_node
from textcompose.core.runtime.frame import Const, Fn, Frame

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


type ForMode = Literal["lines", "list", "blocks"]


class For(Node[Block], dual_kind=True):
    """Loop container iterating `items` and binding `tc.loop` (`item`, `index`/`i`, `num`, `parent`).

    Body children, `Paragraph` / `List` wrappers, and separators are compiled ONCE; at render time
    each iteration simply invokes the pre-compiled body closure with `frame.with_loop(item, idx)`.
    """

    def __init__(
        self,
        items: Lazy[Iterable[Any]],
        *children: Content[Any],
        mode: ForMode = "lines",
        limit: Lazy[int | None] = None,
        more: Content[Inline] | Callable[[int], Content[Inline]] = None,
        sep: str | None = None,
        ordered: bool = False,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.items: Final = items
        self.children: Final = children
        self.mode: Final = mode
        self.limit: Final = limit
        self.more: Final = more
        self.sep: Final = sep
        self.ordered: Final = ordered

    def __getitem__(self, items: Content[Any] | tuple[Content[Any], ...]) -> Self:
        if self.children:
            raise TypeError("For: cannot pass body children in both (...) and [...]")
        body = items if isinstance(items, tuple) else (items,)
        return clone_node(self, children=body)

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        is_inline = self.effective_kind is Inline or compiler.inline_mode
        if self.mode == "blocks" and not is_inline and self.sep is not None:
            raise ComposeError("For(mode='blocks') does not accept sep=; block spacing is controlled by Format")

        items_fn = compiler.compile_raw(self.items)
        limit_fn = compiler.compile_raw(self.limit) if self.limit is not None else None
        more_fn = self.compile_more(compiler) if self.more is not None else None

        def prepare_seq(frame: Frame) -> tuple[list[Any], int] | None:
            raw_items = items_fn(frame)
            if raw_items is None:
                return None
            if isinstance(raw_items, (str, bytes)):
                raise ComposeError("For.items must be a collection of items, not a string/bytes")
            seq = list(raw_items)
            if not seq:
                return None
            lim_val = limit_fn(frame) if limit_fn is not None else None
            remaining = 0
            if isinstance(lim_val, int) and lim_val >= 0 and len(seq) > lim_val:
                remaining = len(seq) - lim_val
                seq = seq[:lim_val]
            return seq, remaining

        if self.mode == "lines" or is_inline:
            line_sep_raw = "\n" if self.sep is None else self.sep
            line_sep = compiler.fmt.escape(line_sep_raw)
            line_body_fn = (
                compiler.compile_inline_seq(self.children, expected_kind=Block)
                if is_inline
                else compiler.compile_inline_seq(self.children, sep="")
            )
            join_inline = compiler.fmt.join_inline

            def render_lines(frame: Frame) -> Any:
                prep = prepare_seq(frame)
                if prep is None:
                    return None
                seq, remaining = prep
                rendered_lines: list[Any] = []
                for idx, item in enumerate(seq):
                    line = line_body_fn(frame.with_loop(item, idx))
                    if line is not None:
                        rendered_lines.append(line)
                if remaining > 0 and more_fn is not None:
                    m_out = more_fn(frame, remaining, len(seq))
                    if m_out is not None:
                        rendered_lines.append(m_out)
                return join_inline(rendered_lines, line_sep) if rendered_lines else None

            if is_inline:
                out_fn = render_lines
            else:
                # Block exports import this module through the nodes package, so resolve wrappers at compile time.
                from textcompose.nodes.blocks import Paragraph

                # Bind the paragraph renderer once, including its format-specific options.
                out_fn = compiler.compile_renders(Paragraph("x"), {"content": render_lines})

            inputs = [items_fn, line_body_fn]
            if limit_fn is not None:
                inputs.append(limit_fn)
            if more_fn is None:
                return compiler.fold(out_fn, *inputs)
            return out_fn

        if self.mode == "list":
            # Resolve the wrapper after node modules are initialized to avoid a package import cycle.
            from textcompose.nodes.blocks import List as ListBlock

            item_body_fn = compiler.compile_block_seq(self.children, expected_kind=Block)
            wrap_para = compiler.fmt.wrap_auto_paragraph
            list_dummy = ListBlock(ordered=self.ordered)

            def list_items_fn(frame: Frame) -> Any:
                prep = prepare_seq(frame)
                if prep is None:
                    return None
                seq, remaining = prep
                eval_items: list[tuple[Any, bool | None]] = []
                for idx, item in enumerate(seq):
                    b_out = item_body_fn(frame.with_loop(item, idx))
                    if b_out is not None:
                        eval_items.append((b_out, None))
                if remaining > 0 and more_fn is not None:
                    m_out = more_fn(frame, remaining, len(seq))
                    if m_out is not None:
                        eval_items.append((wrap_para(m_out), None))
                return eval_items or None

            return compiler.compile_renders(
                list_dummy,
                {
                    "children": list_items_fn,
                    "ordered": Const(self.ordered),
                    "style": Const("1"),
                    "start": Const(1),
                },
                required=("children",),
            )

        # mode == "blocks"
        child_fns = tuple(compiler.compile_child(c, expected_kind=Block) for c in self.children)
        wrap_para = compiler.fmt.wrap_auto_paragraph
        norm_stream = compiler.normalize_block_stream
        join_blocks = compiler.fmt.join_blocks

        def run_blocks(frame: Frame) -> Any:
            prep = prepare_seq(frame)
            if prep is None:
                return None
            seq, remaining = prep
            all_blocks: list[Any] = []
            for idx, item in enumerate(seq):
                iter_frame = frame.with_loop(item, idx)
                for cfn in child_fns:
                    blk = cfn(iter_frame)
                    if blk is not None:
                        all_blocks.append(blk)
            if remaining > 0 and more_fn is not None:
                m_out = more_fn(frame, remaining, len(seq))
                if m_out is not None:
                    all_blocks.append(wrap_para(m_out))
            normalized = norm_stream(all_blocks)
            if not normalized:
                return None
            return join_blocks(normalized)

        return run_blocks

    def compile_more(self, compiler: Compiler) -> Callable[[Frame, int, int], Any]:
        more = self.more
        if callable(more) and not isinstance(more, Node):

            def dyn_more(frame: Frame, remaining: int, index: int) -> Any:
                target = more(remaining)
                more_frame = frame.with_loop(remaining, index)
                return compiler.compile_child(target, expected_kind=Inline)(more_frame)

            return dyn_more

        compiled_more = compiler.compile_child(more, expected_kind=Inline)

        def static_more(frame: Frame, remaining: int, index: int) -> Any:
            return compiled_more(frame.with_loop(remaining, index))

        return static_more
