from datetime import datetime
from typing import Any

from html_to_markdown import ConversionOptions
from lxml.html import HtmlElement

from textcompose.core.errors import LimitError
from textcompose.core.format import Target
from textcompose.core.node import Block, Kind, Node
from textcompose.core.policy import Policy
from textcompose.core.registry import renders
from textcompose.core.runtime.frame import Frame
from textcompose.nodes.blocks import (
    Anchor,
    Button,
    Buttons,
    CodeBlock,
    Doc,
    Footer,
    Gallery,
    Heading,
    List,
    Map,
    Media,
    Paragraph,
    PullQuote,
    Quote,
    Section,
    Table,
)
from textcompose.nodes.blocks._internal.table_types import RenderedCell
from textcompose.nodes.inline import (
    Bold,
    Code,
    Emoji,
    Italic,
    Link,
    Mark,
    Math,
    Mention,
    Ref,
    Spoiler,
    Strike,
    Sub,
    Sup,
    Time,
    Underline,
)
from textcompose.targets._internal.gfm_fragment import (
    clean_text,
    count_dom_chars,
    element,
    join,
    serialize,
    text_content,
    truncate_dom,
)
from textcompose.targets._internal.gfm_fragment import text as dom_text
from textcompose.targets._internal.markdown import convert_to_gfm
from textcompose.targets.text import format_time_fallback

__all__ = ["GitHubFlavoredMarkdown"]


class GitHubFlavoredMarkdown(Target[str]):
    """GitHub Flavored Markdown output built from an intermediate DOM tree."""

    parse_mode = None

    def __init__(self, *, block_sep: str = "\n\n", hard_breaks: bool = False, policy: Policy | None = None) -> None:
        super().__init__(policy=policy)
        self.block_sep = block_sep
        self.hard_breaks = hard_breaks

    def escape(self, text: str) -> HtmlElement | str:
        result = dom_text(text, hard_breaks=self.hard_breaks)
        return result if (len(result) or result.text) else ""

    def join_inline(self, parts: list[Any], sep: Any = "") -> HtmlElement | None:
        return join(parts, sep) if parts else None

    def join_blocks(self, blocks: list[Any]) -> HtmlElement | None:
        return join(blocks, dom_text(self.block_sep)) if blocks else None

    def escape_param(self, text: str) -> str:
        return clean_text(text)

    def apply_limits(self, result: Any, policy: Policy) -> Any:
        if policy.limit_mode != "ignore" and policy.max_blocks:
            raise ValueError("max_blocks is not supported by GitHubFlavoredMarkdown")
        if policy.limit_mode == "ignore" or policy.max_chars <= 0 or result is None or result == "":
            return result
        actual = count_dom_chars(result)
        if actual <= policy.max_chars:
            return result
        if policy.limit_mode == "strict":
            raise LimitError("max_chars", actual, policy.max_chars)
        return truncate_dom(result, policy.max_chars)

    _frame_independent_apply_limits = apply_limits

    def render_divider_block(self, node: Node[Any], *, inside_quote: bool = False) -> Any:
        return element("hr")

    def pack_root(self, value: Any, root_kind: type[Kind] | None, frame: Frame) -> str:
        markup = serialize(value) if isinstance(value, HtmlElement) else (str(value) if value is not None else "")
        if not markup:
            return markup
        return convert_to_gfm(
            markup,
            options=ConversionOptions(
                bullets="-",
                compact_tables=False,
                escape_asterisks=True,
                escape_underscores=True,
                extract_metadata=False,
                output_format="markdown",
                preserve_tags=[
                    "summary",
                    "ins",
                    "sub",
                    "sup",
                    "tg-emoji",
                    "tg-time",
                    "tg-spoiler",
                ],
            ),
        )

    _frame_independent_pack_root = pack_root

    @renders(Bold)
    def render_bold(self, content: Any) -> HtmlElement:
        return element("strong", content)

    @renders(Italic)
    def render_italic(self, content: Any) -> Any:
        return element("em", content)

    @renders(Underline)
    def render_underline(self, content: Any) -> Any:
        return element("ins", content)

    @renders(Strike)
    def render_strike(self, content: Any) -> Any:
        return element("del", content)

    @renders(Spoiler, Mark)
    def render_transparent_inline(self, content: Any) -> Any:
        return content

    @renders(Sub)
    def render_sub(self, content: Any) -> Any:
        return element("sub", content)

    @renders(Sup)
    def render_sup(self, content: Any) -> Any:
        return element("sup", content)

    @renders(Code)
    def render_code(self, content: Any) -> Any:
        return element("code", content)

    @renders(Button)
    def render_button(self, text: Any, url: str | None) -> Any:
        return self.render_link(text, url) if url else text

    @renders(Link)
    def render_link(self, content: Any, url: str) -> Any:
        return element("a", content, attrs={"href": url})

    @renders(Mention)
    def render_mention(self, content: Any) -> Any:
        return content

    @renders(Emoji)
    def render_emoji(self, fallback: Any) -> Any:
        return fallback

    @renders(Time)
    def render_time(self, dt: datetime | int, fmt: str | None, text: Any) -> Any:
        return text if text is not None else self.escape(format_time_fallback(dt, fmt, None))

    @renders(Ref)
    def render_ref(self, content: Any, name: str) -> Any:
        return element("a", content, attrs={"href": f"#{name}"})

    @renders(Math)
    def render_math(self, latex: Any, node: Math[Any]) -> Any:
        if latex is None:
            return None
        value = text_content(latex) if isinstance(latex, HtmlElement) else text_content(join([latex]))
        return element("tc-math", attrs={"data-latex": value, "data-block": str(node.effective_kind is Block)})

    @renders(Doc)
    def render_doc(self, children: HtmlElement | None) -> HtmlElement | None:
        return children

    @renders(Paragraph)
    def render_paragraph(self, content: Any) -> Any:
        return element("p", content)

    @renders(Footer)
    def render_footer(self, content: Any) -> Any:
        return element("em", content)

    @renders(Heading)
    def render_heading(self, content: Any, level: int) -> Any:
        return element(f"h{max(1, min(6, level))}", content)

    @renders(Anchor)
    def render_anchor(self, name: str) -> Any:
        return element("tc-anchor", attrs={"id": name})

    @renders(Section)
    def render_section(self, children: Any, title: Any, open: bool | None, level: int) -> Any:
        if open is not None:
            summary = element("summary", title) if title is not None else ""
            attrs = {"open": ""} if open else None
            return element("details", join([summary, children]), attrs=attrs)
        return join([element(f"h{max(1, min(6, level))}", title), children]) if title is not None else children

    @renders(List)
    def render_list(self, children: list[tuple[Any, bool | None]], ordered: bool, style: str, start: int) -> Any:
        tag = "ol" if ordered else "ul"
        attrs = {"start": str(start)} if ordered and start != 1 else None
        item_markup: list[HtmlElement] = []
        for body, checked in children:
            if checked is None:
                item_markup.append(element("li", body))
                continue
            checkbox = element(
                "input",
                attrs={"type": "checkbox", "disabled": "", "checked": ""}
                if checked
                else {"type": "checkbox", "disabled": ""},
            )
            item_markup.append(element("li", join([checkbox, dom_text(" "), body])))
        return element(tag, join(item_markup), attrs=attrs)

    @renders(Quote)
    def render_quote(self, children: Any, credit: Any) -> Any:
        contents = element("p", children)
        if credit is not None:
            contents = join([contents, element("p", join([dom_text("— "), element("em", credit)]))])
        return element("blockquote", contents)

    @renders(PullQuote)
    def render_pull_quote(self, content: Any, credit: Any) -> Any:
        quote = element("p", element("em", join([dom_text("«"), content, dom_text("»")])))
        if credit is not None:
            quote = join([quote, element("p", join([dom_text("— "), credit]))])
        return element("blockquote", quote)

    @renders(CodeBlock)
    def render_code_block(self, code: str, lang: str | None) -> Any:
        attrs = {"class": f"language-{lang}"} if lang else None
        return element("pre", element("code", dom_text(code), attrs=attrs))

    @renders(Table)
    def render_table(self, children: list[list[RenderedCell]], caption: Any, align: tuple[str, ...]) -> Any:
        if not children:
            return ""
        head_cells = children[0]
        has_header = any(cell.get("header") for cell in head_cells)
        output_rows: list[HtmlElement] = []
        if not has_header:
            width = max(len(row) for row in children)
            headers = []
            for index in range(width):
                cell_align = align[index] if index < len(align) else None
                attrs = {"style": f"text-align: {cell_align}"} if cell_align else None
                headers.append(element("th", attrs=attrs))
            output_rows.append(element("tr", join(headers)))
        for row_idx, row in enumerate(children):
            cells = []
            for cell in row:
                tag = "th" if row_idx == 0 and has_header else "td"
                cell_align = cell.get("align")
                attrs = {"style": f"text-align: {cell_align}"} if cell_align else None
                cells.append(element(tag, cell["text"] if cell["text"] is not None else "", attrs=attrs))
            output_rows.append(element("tr", join(cells)))
        table_body = join(output_rows)
        table = element("table", table_body)
        return join([element("p", caption), table]) if caption is not None else table

    @renders(Media)
    def render_media(self, src: str, kind: str, caption: Any) -> Any:
        if kind in ("photo", "animation"):
            return element(
                "img",
                attrs={
                    "src": src,
                    "alt": text_content(caption) if caption is not None else kind,
                },
            )
        label = caption if caption is not None else dom_text(kind)
        return element("a", label, attrs={"href": src})

    @renders(Gallery)
    def render_gallery(self, media: list[HtmlElement], caption: Any) -> Any:
        body = join(media)
        if caption is not None:
            body = join([body, element("p", element("em", caption))])
        return element("div", body)

    @renders(Map)
    def render_map(self, coords: tuple[float, float], zoom: int, caption: Any) -> Any:
        lat, lon = coords
        url = f"https://maps.google.com/?q={lat},{lon}&z={zoom}"
        return element("a", caption if caption is not None else dom_text(f"{lat}, {lon}"), attrs={"href": url})

    @renders(Buttons)
    def render_buttons(self, buttons: list[tuple[Any, str | None, Button]]) -> Any:
        parts = [element("a", label, attrs={"href": url}) if url else label for label, url, _ in buttons]
        return join(parts, dom_text(" · "))
