from typing import TYPE_CHECKING

from textcompose.core.compiler import Compiler
from textcompose.core.errors import ComposeError
from textcompose.core.node import Inline
from textcompose.core.runtime.frame import EMPTY_FRAME, NONE_CONST, Const, Fn, Frame
from textcompose.nodes.blocks._internal.table_types import Align, RenderedCell, VerticalAlign

if TYPE_CHECKING:
    from textcompose.nodes.blocks.tables import Cell, Row, Table


def compile_table(self: Table, compiler: Compiler, *, row_cls: type[Row], cell_cls: type[Cell]) -> Fn:
    col_aligns = self.align or ()
    all_const = True

    # Compile headers once at compile time (validating kinds immediately!)
    hdr_specs: list[tuple[Fn, Align | None]] = []
    if self.headers:
        for c_idx, h in enumerate(self.headers):
            h_fn = compiler.compile_child(h, expected_kind=Inline)
            if not isinstance(h_fn, Const):
                all_const = False
            default_align = col_aligns[c_idx] if c_idx < len(col_aligns) else None
            hdr_specs.append((h_fn, default_align))

    # Compile rows & cells once at compile time (validating strict Inline cells immediately!)
    type CellSpec = tuple[Fn | None, Fn, bool, Align | None, VerticalAlign | None, int, int]
    row_specs: list[tuple[Fn | None, tuple[CellSpec, ...]]] = []

    for row_item in self.children:
        if isinstance(row_item, row_cls):
            r_when = compiler.compile_raw(row_item.when) if row_item.when is not None else None
            if isinstance(r_when, Const) and not bool(r_when.value):
                continue
            if r_when is not None and not isinstance(r_when, Const):
                all_const = False
                r_when_dyn: Fn | None = r_when
            else:
                r_when_dyn = None
            raw_cells = row_item.cells
            row_is_header = row_item.header
        elif isinstance(row_item, (tuple, list)):
            r_when_dyn = None
            raw_cells = tuple(row_item)
            row_is_header = False
        else:
            raise ComposeError(f"Table expects Row or tuple/list of cells, got {type(row_item).__name__}")

        compiled_cells: list[CellSpec] = []
        for c_idx, cell_item in enumerate(raw_cells):
            default_align = col_aligns[c_idx] if c_idx < len(col_aligns) else None
            if isinstance(cell_item, cell_cls):
                c_when = compiler.compile_raw(cell_item.when) if cell_item.when is not None else None
                if isinstance(c_when, Const) and not bool(c_when.value):
                    continue
                if c_when is not None and not isinstance(c_when, Const):
                    all_const = False
                    c_when_dyn: Fn | None = c_when
                else:
                    c_when_dyn = None
                c_fn = compiler.compile_inline_seq(cell_item.content, sep="")
                if not isinstance(c_fn, Const):
                    all_const = False
                compiled_cells.append(
                    (
                        c_when_dyn,
                        c_fn,
                        cell_item.header or row_is_header,
                        cell_item.align or default_align,
                        cell_item.valign,
                        cell_item.colspan,
                        cell_item.rowspan,
                    )
                )
            else:
                c_fn = compiler.compile_child(cell_item, expected_kind=Inline)
                if not isinstance(c_fn, Const):
                    all_const = False
                compiled_cells.append((None, c_fn, row_is_header, default_align, None, 1, 1))

        if compiled_cells:
            row_specs.append((r_when_dyn, tuple(compiled_cells)))

    hdr_tuple = tuple(hdr_specs)
    rows_tuple = tuple(row_specs)
    if not hdr_tuple and not rows_tuple:
        return NONE_CONST

    cap_fn = compiler.compile_child(self.caption, expected_kind=Inline) if self.caption is not None else NONE_CONST
    if not isinstance(cap_fn, Const):
        all_const = False

    def collect_rows(frame: Frame) -> list[list[RenderedCell]] | None:
        eval_rows: list[list[RenderedCell]] = []
        if hdr_tuple:
            eval_rows.append(
                [
                    {
                        "text": h_fn(frame),
                        "header": True,
                        "align": d_align,
                        "valign": None,
                        "colspan": 1,
                        "rowspan": 1,
                    }
                    for h_fn, d_align in hdr_tuple
                ]
            )
        for r_when, cells in rows_tuple:
            if r_when is not None and not bool(r_when(frame)):
                continue
            rendered_row: list[RenderedCell] = []
            for c_when, c_fn, is_hdr, c_align, c_valign, cspan, rspan in cells:
                if c_when is not None and not bool(c_when(frame)):
                    continue
                rendered_row.append(
                    {
                        "text": c_fn(frame),
                        "header": is_hdr,
                        "align": c_align,
                        "valign": c_valign,
                        "colspan": cspan,
                        "rowspan": rspan,
                    }
                )
            if rendered_row:
                eval_rows.append(rendered_row)
        return eval_rows or None

    rows_fn: Fn = Const(collect_rows(EMPTY_FRAME)) if all_const else collect_rows
    return compiler.compile_renders(
        self,
        {"children": rows_fn, "caption": cap_fn, "align": Const(col_aligns)},
        required=("children",),
    )
