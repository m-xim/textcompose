from typing import TYPE_CHECKING, Any, Final, Literal

from textcompose.core.node import Block, BlockContent, Container, Inline, Items, Kind, Lazy
from textcompose.core.runtime.frame import EMPTY_FRAME, NONE_CONST, Const, Fn, Frame
from textcompose.core.runtime.list_markers import format_list_marker

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler

type ListStyle = Literal["1", "a", "A", "i", "I"]


class Item(Container[Block, Block | Inline]):
    """Single list item supporting nested blocks and optional task checkbox (`checked=True/False/None`)."""

    def __init__(
        self,
        *children: BlockContent,
        checked: Lazy[bool | None] = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.children: Final = children
        self.checked: Final = checked


class List[K: Kind = Block](Container[K, Block | Inline], dual_kind=True):
    """Ordered or unordered list (`List[Inline](...)` lowers items into a single newline-separated inline stream)."""

    def __init__(
        self,
        *children: Items[Block | Inline],
        ordered: Lazy[bool] = False,
        style: Lazy[ListStyle] = "1",
        start: Lazy[int] = 1,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.children: Final = children
        self.ordered: Final = ordered
        self.style: Final = style
        self.start: Final = start

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        is_inline = self.effective_kind is Inline or compiler.inline_mode
        sub_c = compiler.with_context(inline_mode=True) if is_inline else compiler

        ordered_raw = compiler.compile_param(self.ordered)
        ordered_fn = compiler.transform(ordered_raw, bool)
        style_raw = compiler.compile_param(self.style)
        style_fn = compiler.transform(style_raw, lambda value: str(value or "1"))
        start_raw = compiler.compile_param(self.start)
        start_fn = compiler.transform(start_raw, lambda value: value if isinstance(value, int) else 1)

        # Pre-compile every child / `Item` ONCE at compile time!
        item_entries: list[tuple[Fn | None, Fn, Fn]] = []  # (when_fn, body_fn, checked_fn)
        all_const = isinstance(ordered_fn, Const) and isinstance(style_fn, Const) and isinstance(start_fn, Const)

        for child in self.children:
            if isinstance(child, Item):
                w_fn = sub_c.compile_raw(child.when) if child.when is not None else None
                if isinstance(w_fn, Const) and not bool(w_fn.value):
                    continue
                chk_fn = sub_c.compile_param(child.checked) if child.checked is not None else NONE_CONST
                b_fn = sub_c.compile_block_seq(child.children, expected_kind=Block)
                if isinstance(b_fn, Const) and b_fn.value is None:
                    continue
                if (
                    (w_fn is not None and not isinstance(w_fn, Const))
                    or not isinstance(b_fn, Const)
                    or not isinstance(chk_fn, Const)
                ):
                    all_const = False
                item_entries.append((None if isinstance(w_fn, Const) else w_fn, b_fn, chk_fn))
            else:
                b_fn = sub_c.compile_child(child, expected_kind=Block)
                if isinstance(b_fn, Const) and b_fn.value is None:
                    continue
                if not isinstance(b_fn, Const):
                    all_const = False
                item_entries.append((None, b_fn, NONE_CONST))

        if not item_entries:
            return NONE_CONST

        entries_tuple = tuple(item_entries)

        def collect_items(frame: Frame) -> list[tuple[Any, bool | None]] | None:
            out: list[tuple[Any, bool | None]] = []
            for w_fn, b_fn, chk_fn in entries_tuple:
                if w_fn is not None and not bool(w_fn(frame)):
                    continue
                body = b_fn(frame)
                if body is not None:
                    out.append((body, chk_fn(frame)))
            return out or None

        if is_inline:
            escape = sub_c.fmt.escape
            join_inline = sub_c.fmt.join_inline
            sep = escape("\n")

            def list_inline(frame: Frame) -> Any:
                eval_items = collect_items(frame)
                if eval_items is None:
                    return None
                ord_val = ordered_fn(frame)
                st_val = style_fn(frame)
                sr_val = start_fn(frame)
                lines: list[Any] = []
                for idx, (item_val, checked) in enumerate(eval_items):
                    marker = format_list_marker(
                        index=sr_val + idx,
                        ordered=ord_val,
                        style=st_val,
                        checked=checked,
                    )
                    prefix = escape(f"{marker} ")
                    lines.append(join_inline([prefix, item_val], ""))
                return join_inline(lines, sep)

            return Const(list_inline(EMPTY_FRAME)) if all_const else list_inline

        items_fn: Fn = Const(collect_items(EMPTY_FRAME)) if all_const else collect_items
        return compiler.compile_renders(
            self,
            {
                "children": items_fn,
                "ordered": ordered_fn,
                "style": style_fn,
                "start": start_fn,
            },
            required=("children",),
        )
