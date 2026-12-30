from datetime import datetime
from typing import Any

from textcompose.core.node import Node
from textcompose.core.registry import renders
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
from textcompose.targets.text import (
    TextFormat,
    format_time_fallback,
    render_gfm_table,
    render_text_list,
)


class Plain(TextFormat):
    """Unescaped plain-text representation stripping markup while preserving semantic structure."""

    parse_mode = None

    def escape(self, text: str) -> str:
        return text

    def escape_param(self, text: str) -> str:
        return text

    def render_divider_block(self, node: Node[Any], *, inside_quote: bool = False) -> str:
        return "———" if inside_quote else "---"

    # --- Inline ---
    @renders(Bold, Italic, Underline, Strike, Spoiler, Mark, Sub, Sup, Code)
    def render_style(self, content: str | None) -> str | None:
        return content

    @renders(Button)
    def render_button(self, text: str | None, url: str | None) -> str | None:
        return self.render_link(text, url) if url else text

    @renders(Link)
    def render_link(self, content: str | None, url: str) -> str | None:
        if url.startswith("#") or content == url:
            return content
        return f"{content} ({url})"

    @renders(Mention)
    def render_mention(self, content: str | None) -> str | None:
        return content

    @renders(Emoji)
    def render_emoji(self, fallback: str | None) -> str | None:
        return fallback

    @renders(Time)
    def render_time(self, dt: datetime | int, fmt: str | None, text: str | None) -> str:
        return format_time_fallback(dt, fmt, text)

    @renders(Ref)
    def render_ref(self, content: str | None) -> str | None:
        return content

    @renders(Math)
    def render_math(self, latex: str | None) -> str | None:
        return latex

    # --- Blocks ---
    @renders(Doc)
    def render_doc(self, children: str) -> str:
        return children or ""

    @renders(Paragraph, Footer)
    def render_paragraph(self, content: str | None) -> str | None:
        return content

    @renders(Heading)
    def render_heading(self, content: str | None) -> str | None:
        return content

    @renders(Anchor)
    def render_anchor(self) -> None:
        return None

    @renders(Section)
    def render_section(self, children: str, title: str | None) -> str:
        return f"{title}\n\n{children}" if title else children

    @renders(List)
    def render_list(self, children: list[tuple[str, bool | None]], ordered: bool, style: str, start: int) -> str:
        return render_text_list(children, ordered=ordered, style=style, start=start, bullet="•")

    @renders(Quote)
    def render_quote(self, children: str, credit: str | None) -> str:
        quoted = "\n".join(f"│ {line}" if line else "│" for line in children.splitlines())
        return f"{quoted}\n— {credit}" if credit else quoted

    @renders(PullQuote)
    def render_pull_quote(self, content: str, credit: str | None) -> str | None:
        base = f"«{content}»"
        return f"{base} — {credit}" if credit else base

    @renders(CodeBlock)
    def render_code_block(self, code: str) -> str:
        return code

    @renders(Table)
    def render_table(self, children: list[list[RenderedCell]], caption: str | None, align: tuple[str, ...]) -> str:
        return render_gfm_table(children, caption=caption, align=align)

    @renders(Media)
    def render_media(self, src: str, kind: str, caption: str | None) -> str:
        head = f"[{kind}: {src}]"
        return f"{head}\n{caption}" if caption else head

    @renders(Gallery)
    def render_gallery(self, media: list[str], caption: str | None) -> str:
        joined = "\n".join(media)
        return f"{joined}\n{caption}" if caption else joined

    @renders(Map)
    def render_map(self, coords: tuple[float, float], caption: str | None) -> str:
        lat, lon = coords
        coords_str = f"{lat}, {lon}"
        return f"{caption} ({coords_str})" if caption else coords_str

    @renders(Buttons)
    def render_buttons(self, buttons: list[tuple[str, str | None, Button]]) -> str:
        parts = [f"[{label} ({url})]" if url else f"[{label}]" for label, url, _ in buttons]
        return " ".join(parts)
