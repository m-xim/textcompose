from collections.abc import Callable
from datetime import datetime
from typing import Any

from textcompose.core.errors import LimitError
from textcompose.core.format import Target
from textcompose.core.node import Kind
from textcompose.core.policy import Policy
from textcompose.core.runtime.frame import Frame
from textcompose.core.runtime.list_markers import format_list_marker
from textcompose.nodes.blocks._internal.table_types import RenderedCell


class TextFormat(Target[str]):
    """Abstract base for plain text, Telegram HTML, GFM, and Telegram MarkdownV2 targets.

    Siblings inherit from `TextFormat` directly rather than from `Plain`, so custom user nodes missing
    a `@renders(HTML)` implementation fail loudly instead of silently degrading to unescaped plain text.
    """

    def __init__(self, *, block_sep: str = "\n\n", policy: Policy | None = None) -> None:
        super().__init__(policy=policy)
        self.block_sep = block_sep

    def join_inline(self, parts: list[Any], sep: Any = "") -> Any:
        if not parts:
            return None
        if len(parts) == 1:
            return parts[0]
        return sep.join(parts) or None

    def join_blocks(self, blocks: list[Any]) -> Any:
        if not blocks:
            return None
        if len(blocks) == 1:
            return blocks[0]
        return self.block_sep.join(blocks) or None

    def pack_root(self, value: Any, root_kind: type[Kind] | None, frame: Frame) -> str:
        if value is None:
            return ""
        return str(value)

    _frame_independent_pack_root = pack_root

    def apply_limits(self, result: str, policy: Policy) -> str:
        if policy.limit_mode != "ignore" and policy.max_blocks:
            raise ValueError("max_blocks is not supported by text targets")
        if policy.limit_mode == "ignore" or policy.max_chars <= 0 or len(result) <= policy.max_chars:
            return result
        if policy.limit_mode == "strict":
            raise LimitError("max_chars", len(result), policy.max_chars)
        return self.truncate_result(result, policy.max_chars)

    def truncate_result(self, result: str, max_chars: int) -> str:
        return truncate_text_budget(result, max_chars)

    _frame_independent_apply_limits = apply_limits


def format_time_fallback(dt: datetime | int, fmt_str: str | None, text: str | None) -> str:
    if text:
        return text
    dt_obj = datetime.fromtimestamp(dt) if isinstance(dt, int) else dt  # noqa: DTZ006
    if fmt_str:
        return dt_obj.strftime(fmt_str) if "%" in fmt_str else dt_obj.isoformat(sep=" ", timespec="minutes")
    return dt_obj.isoformat(sep=" ", timespec="minutes")


def render_text_list(
    items: list[tuple[str, bool | None]],
    *,
    ordered: bool,
    style: str,
    start: int,
    bullet: str = "•",
    escape_marker: Callable[[str], str] | None = None,
) -> str:
    lines: list[str] = []
    for idx, (body, checked) in enumerate(items):
        marker = format_list_marker(
            index=start + idx,
            ordered=ordered,
            style=style,
            checked=checked,
            bullet=bullet,
        )
        rendered_marker = escape_marker(marker) if escape_marker is not None else marker
        body_lines = str(body).splitlines() or [""]
        first = f"{rendered_marker} {body_lines[0]}"
        indent = " " * (len(marker) + 1)
        rest = [f"{indent}{ln}" for ln in body_lines[1:]]
        lines.append("\n".join([first, *rest]))
    return "\n".join(lines)


def render_gfm_table(
    rows: list[list[RenderedCell]],
    *,
    caption: str | None = None,
    align: tuple[str, ...] = (),
) -> str:
    """Format evaluated table rows into a clean GFM / ASCII pipe table."""
    if not rows:
        return ""
    col_count = max(len(r) for r in rows)
    str_grid: list[list[str]] = []
    for r in rows:
        row_cells = [(str(c["text"]) if c["text"] is not None else "").replace("\n", " ") for c in r]
        while len(row_cells) < col_count:
            row_cells.append("")
        str_grid.append(row_cells)

    widths = [max(3, *(len(r[c]) for r in str_grid)) for c in range(col_count)]

    def fmt_row(cells: list[str]) -> str:
        padded = [cells[c].ljust(widths[c]) for c in range(col_count)]
        return "| " + " | ".join(padded) + " |"

    has_header = any(c.get("header") for c in rows[0])
    out_lines: list[str] = []
    if has_header:
        out_lines.append(fmt_row(str_grid[0]))
        seps: list[str] = []
        for c in range(col_count):
            al = align[c] if c < len(align) else rows[0][c].get("align") if c < len(rows[0]) else None
            w = widths[c]
            if al == "center":
                seps.append(":" + "-" * max(1, w - 2) + ":")
            elif al == "right":
                seps.append("-" * max(1, w - 1) + ":")
            elif al == "left":
                seps.append(":" + "-" * max(1, w - 1))
            else:
                seps.append("-" * w)
        out_lines.append("| " + " | ".join(seps) + " |")
        data_rows = str_grid[1:]
    else:
        data_rows = str_grid

    out_lines.extend(fmt_row(r) for r in data_rows)

    table_str = "\n".join(out_lines)
    return f"{caption}\n{table_str}" if caption else table_str


def truncate_text_budget(text: str, max_chars: int) -> str:
    if max_chars > 0 and len(text) > max_chars:
        if max_chars <= 1:
            return text[:max_chars]
        return text[: max_chars - 1] + "…"
    return text
