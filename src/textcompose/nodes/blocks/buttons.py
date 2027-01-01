from typing import TYPE_CHECKING, Annotated, Any, Final, Self

from textcompose.core.node import Block, Container, Content, Inline, Lazy, Node, NodeOpts
from textcompose.core.require import Require
from textcompose.core.runtime.frame import EMPTY_FRAME, NONE_CONST, Const, Fn, Frame
from textcompose.nodes.blocks.tables import Align

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class Button(Node[Inline]):
    """Rich inline button inside a `Buttons` block."""

    def __init__(
        self,
        text: Annotated[Content[Inline], Require()],
        *,
        url: Lazy[str | None] = None,
        when: Lazy[bool] | None = None,
        opts: NodeOpts[Self] = None,
    ) -> None:
        super().__init__(when=when, opts=opts)
        self.text: Final = text
        self.url: Final = url


class Buttons(Container[Block, Inline]):
    """In-message button group with optional layout hints."""

    _children_attr = "buttons"

    def __init__(
        self,
        *buttons: Button,
        align: Align | None = None,
        per_row: int | None = None,
        when: Lazy[bool] | None = None,
        opts: NodeOpts[Self] = None,
    ) -> None:
        super().__init__(when=when, opts=opts)
        self.buttons: Final = buttons
        self.align: Final = align
        self.per_row: Final = max(1, per_row) if per_row is not None else None

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        btn_specs: list[tuple[Fn | None, Fn, Fn, Button]] = []
        all_const = True
        for btn in self.buttons:
            w_fn = compiler.compile_raw(btn.when) if btn.when is not None else None
            if isinstance(w_fn, Const) and not bool(w_fn.value):
                continue
            if w_fn is not None and not isinstance(w_fn, Const):
                all_const = False
                w_dyn: Fn | None = w_fn
            else:
                w_dyn = None

            lbl_fn = compiler.compile_child(btn.text, expected_kind=Inline)
            if isinstance(lbl_fn, Const) and lbl_fn.value is None:
                continue
            url_fn = compiler.compile_param(btn.url) if btn.url is not None else NONE_CONST
            if not isinstance(lbl_fn, Const) or not isinstance(url_fn, Const):
                all_const = False
            btn_specs.append((w_dyn, lbl_fn, url_fn, btn))

        if not btn_specs:
            return NONE_CONST

        specs_tuple = tuple(btn_specs)

        def collect_btns(frame: Frame) -> list[tuple[Any, str | None, Button]] | None:
            eval_btns: list[tuple[Any, str | None, Button]] = []
            for w_fn, lbl_fn, url_fn, btn in specs_tuple:
                if w_fn is not None and not bool(w_fn(frame)):
                    continue
                label = lbl_fn(frame)
                if label is None:
                    continue
                uval = url_fn(frame)
                eval_btns.append((label, str(uval) if uval is not None else None, btn))
            return eval_btns or None

        buttons_fn: Fn = Const(collect_btns(EMPTY_FRAME)) if all_const else collect_btns
        return compiler.compile_renders(
            self,
            {"buttons": buttons_fn, "align": Const(self.align), "per_row": Const(self.per_row)},
            required=("buttons",),
        )
