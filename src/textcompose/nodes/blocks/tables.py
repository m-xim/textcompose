from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, Literal

from textcompose.core.node import Block, Container, Content, Inline, Kind, Lazy, Node, Option
from textcompose.core.runtime.frame import Fn

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class TableRowKind(Kind):
    """Kind for `Row` inside `Table`."""


class TableCellKind(Kind):
    """Kind for `Cell` inside `Row`."""


type Align = Literal["left", "center", "right"]
type VerticalAlign = Literal["top", "middle", "bottom"]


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
    ) -> None:
        super().__init__(when=when)
        self.children: Final = children
        self.headers: Final = tuple(headers) if headers is not None else None
        self.align: Final = tuple(align) if align is not None else None
        self.caption: Final = caption

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        # The table compiler imports Table's row and cell types, so load it after this module is initialized.
        from textcompose.nodes.blocks._internal.table_compiler import compile_table

        return compile_table(self, compiler)


@dataclass(frozen=True, slots=True)
class TableStyle(Option[Table]):
    """Optional table presentation hints interpreted by each target."""

    compact: bool = False
    striped: bool = False
    bordered: bool = False
