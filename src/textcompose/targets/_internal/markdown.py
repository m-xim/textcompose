import re
from html import escape
from typing import Any
from uuid import uuid4

from html_to_markdown import ConversionOptions, NodeContext, convert
from lxml.html import HtmlElement, fragment_fromstring

# Only table alignment requires a separate DOM. A case-insensitive prefix
# also covers malformed tags and harmless false positives.
_TABLE_PREFIX = re.compile(r"<table", re.IGNORECASE | re.ASCII)


def convert_source(source: str, options: ConversionOptions) -> str:
    alignments = []
    if _TABLE_PREFIX.search(source):
        fragment = fragment_fromstring(source, create_parent="div")
        alignments = [table_alignment(table) for table in fragment.iter("table")]
    visitor: Any = GfmVisitor(alignments)
    result = convert(source, options, visitor=visitor).content or ""
    for marker, original, replacement in visitor.table_replacements:
        result = replace_table(result, marker, original, replacement)
    return result.rstrip("\n")


def replace_table(result: str, marker: str, original: str, replacement: str) -> str:
    """Replace a table while preserving prefixes added by enclosing blocks."""
    old_lines = original.splitlines()
    new_lines = replacement.splitlines()
    if not old_lines or len(old_lines) != len(new_lines):
        return result.replace(marker, "")

    prefix = r"([ \t]*(?:>[ \t]?[ \t]*)*)"
    pattern = "(?m)^" + "".join(prefix + re.escape(line) + r"\n" for line in old_lines)
    pattern += prefix + re.escape(marker)
    match = re.search(pattern, result)
    if match is None:
        return result.replace(marker, "")
    updated = "".join(match.group(index + 1) + line + "\n" for index, line in enumerate(new_lines))
    return result[: match.start()] + updated + result[match.end() :]


def table_alignment(table: HtmlElement) -> tuple[str | None, ...]:
    rows = table.iter("tr")
    header = next(
        (row for row in rows if all(cell.tag == "th" for cell in row if cell.tag in ("th", "td"))),
        None,
    )
    if header is None:
        return ()

    alignments: list[str | None] = []
    for cell in header:
        if cell.tag not in ("th", "td"):
            continue
        alignment = cell.get("align")
        if alignment is None:
            alignment = next(
                (
                    declaration.split(":", 1)[1].strip()
                    for declaration in cell.get("style", "").split(";")
                    if declaration.split(":", 1)[0].strip().lower() == "text-align" and ":" in declaration
                ),
                None,
            )
        alignments.append(alignment.lower() if alignment else None)
    return tuple(alignments)


class GfmVisitor:
    def __init__(self, alignments: list[tuple[str | None, ...]]) -> None:
        self.open_stack: list[bool] = []
        self.alignments = iter(alignments)
        self.table_stack: list[tuple[str | None, ...]] = []
        self.table_replacements: list[tuple[str, str, str]] = []

    def visit_details(self, context: NodeContext, is_open: bool) -> dict[str, str]:
        self.open_stack.append(is_open)
        return {"type": "continue"}

    def visit_element_end(self, context: NodeContext, output: str) -> dict[str, str]:
        if context.tag_name == "tc-anchor":
            name = escape(context.attributes().get("id", ""), quote=True)
            return {"type": "custom", "output": f'<a name="{name}"></a>\n\n'}
        if context.tag_name == "tc-math":
            attributes = context.attributes()
            latex = attributes.get("data-latex", "")
            if attributes.get("data-block") == "True":
                return {"type": "custom", "output": f"$$\n{latex}\n$$\n\n"}
            return {"type": "custom", "output": f"${latex}$"}
        if context.tag_name != "details":
            return {"type": "continue"}
        opening = "<details open>" if self.open_stack.pop() else "<details>"
        return {"type": "custom", "output": f"{opening}\n{output.rstrip()}\n</details>\n\n"}

    def visit_table_start(self, context: NodeContext) -> dict[str, str]:
        self.table_stack.append(next(self.alignments, ()))
        return {"type": "continue"}

    def visit_table_end(self, context: NodeContext, output: str) -> dict[str, str]:
        alignment = self.table_stack.pop()
        lines = output.splitlines(keepends=True)
        separator = re.compile(r"^\s*\|(?:\s*:?-+:?\s*\|)+\s*$")
        for line_index, line in enumerate(lines):
            if not separator.match(line):
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            for index, cell_alignment in enumerate(alignment[: len(cells)]):
                if cell_alignment not in ("left", "right", "center"):
                    continue
                width = max(1, len(cells[index].replace(":", "")))
                cells[index] = {
                    "left": ":" + "-" * (width - 1),
                    "right": "-" * (width - 1) + ":",
                    "center": ":" + "-" * max(1, width - 2) + ":",
                }[cell_alignment]
            lines[line_index] = "| " + " | ".join(cells) + " |" + ("\n" if line.endswith("\n") else "")
            break
        marker = f"TEXTCOMPOSETABLE{uuid4().hex}END"
        self.table_replacements.append((marker, output, "".join(lines)))
        return {"type": "custom", "output": marker}


def convert_to_gfm(source: str, options: ConversionOptions) -> str:
    return convert_source(source, options)
