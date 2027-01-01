from typing import TYPE_CHECKING, Any, Final, Self

from textcompose.core.node import Block, Container, Content, Inline, Kind, Lazy, Node, NodeOpts
from textcompose.core.runtime.frame import Fn
from textcompose.nodes.blocks._internal.table_compiler import compile_table
from textcompose.nodes.blocks._internal.table_types import Align, VerticalAlign

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class TableRowKind(Kind):
    """Kind for `Row` inside `Table`."""


class TableCellKind(Kind):
    """Kind for `Cell` inside `Row`."""


class Cell(Node[TableCellKind]):
    """Table cell accepting strictly `Inline` content (blocks inside `Cell` raise `ComposeError`)."""

    def __init__(
        self,
        *content: Content[Inline],
        header: bool = False,
        align: Align | None = None,
        valign: VerticalAlign | None = None,
        colspan: int = 1,
        rowspan: int = 1,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.content: Final = content
        self.header: Final = header
        self.align: Final = align
        self.valign: Final = valign
        self.colspan: Final = colspan
        self.rowspan: Final = rowspan


class Row(Node[TableRowKind]):
    """Table row containing `Cell`s or inline values (auto-wrapped into `Cell`)."""

    def __init__(
        self,
        *cells: Content[Inline] | Cell,
        header: bool = False,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.cells: Final = cells
        self.header: Final = header


class Table(Container[Block, Any]):
    """Structured table block supporting `headers`, column `align`, `caption`, and `Row`/`Cell` children."""

    def __init__(
        self,
        *children: Row | tuple[Content[Inline], ...] | list[Content[Inline]],
        headers: tuple[Content[Inline], ...] | list[Content[Inline]] | None = None,
        align: tuple[Align, ...] | list[Align] | None = None,
        caption: Content[Inline] = None,
        when: Lazy[bool] | None = None,
        opts: NodeOpts[Self] = None,
    ) -> None:
        super().__init__(when=when, opts=opts)
        self.children: Final = children
        self.headers: Final = tuple(headers) if headers is not None else None
        self.align: Final = tuple(align) if align is not None else None
        self.caption: Final = caption

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        return compile_table(self, compiler, row_cls=Row, cell_cls=Cell)
