import re
from datetime import datetime
from functools import lru_cache
from typing import TYPE_CHECKING, Any, overload

from textcompose.core.node import Block, Node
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
)

if TYPE_CHECKING:
    from aiogram.utils.text_decorations import MarkdownDecoration


@lru_cache(maxsize=1)
def get_markdown_decoration() -> MarkdownDecoration:
    # aiogram is optional, so load its Telegram-specific serializer only when this target runs.
    try:
        from aiogram.utils.text_decorations import markdown_decoration
    except ImportError as error:
        raise ImportError("TelegramMarkdownV2 requires the optional 'aiogram' extra") from error
    return markdown_decoration


@overload
def format_decoration(method: str, content: str, opening: str, closing: str | None = None) -> str: ...


@overload
def format_decoration(method: str, content: None, opening: str, closing: str | None = None) -> None: ...


def format_decoration(method: str, content: str | None, opening: str, closing: str | None = None) -> str | None:
    if content is None:
        return None
    closing = opening if closing is None else closing
    if content.startswith(opening) and content.endswith(closing):
        return content
    return getattr(get_markdown_decoration(), method)(content)


class TelegramMarkdownV2(TextFormat):
    """Telegram `MarkdownV2` string format with full spec-compliant character & URL escaping."""

    parse_mode = "MarkdownV2"

    def escape(self, text: str) -> str:
        return get_markdown_decoration().quote(text)

    def escape_param(self, text: str) -> str:
        link = get_markdown_decoration().link("", text)
        return link[3:-1]

    def render_divider_block(self, node: Node[Any], *, inside_quote: bool = False) -> str:
        return self.escape("———" if inside_quote else "──────────")

    @staticmethod
    def unescape_mdv2(escaped: str) -> str:
        return re.sub(r"\\([_*\[\]()~`>#+\-=|{}.!\\])", r"\1", escaped)

    # --- Inline ---
    @renders(Bold, Mark)
    def render_bold(self, content: str | None) -> str | None:
        return format_decoration("bold", content, "*")

    @renders(Italic)
    def render_italic(self, content: str | None) -> str | None:
        return format_decoration("italic", content, "_\r", "_\r")

    @renders(Underline)
    def render_underline(self, content: str | None) -> str | None:
        return format_decoration("underline", content, "__\r", "__\r")

    @renders(Strike)
    def render_strike(self, content: str | None) -> str | None:
        return format_decoration("strikethrough", content, "~")

    @renders(Spoiler)
    def render_spoiler(self, content: str | None) -> str | None:
        return format_decoration("spoiler", content, "||")

    @renders(Sub, Sup)
    def render_sub_sup(self, content: str | None) -> str | None:
        return content

    @renders(Code)
    def render_code(self, content: str) -> str | None:
        raw = self.unescape_mdv2(content).replace("\\", "\\\\").replace("`", "\\`")
        return get_markdown_decoration().code(raw)

    @renders(Button)
    def render_button(self, text: str, url: str | None) -> str | None:
        return self.render_link(text, url) if url else text

    @renders(Link)
    def render_link(self, content: str, url: str) -> str | None:
        if url.startswith("#"):
            return content
        return get_markdown_decoration().link(content, self.unescape_mdv2(url))

    @renders(Mention)
    def render_mention(self, content: str, identifier: int | str | None) -> str | None:
        if identifier is None:
            return content
        if isinstance(identifier, str) and identifier.startswith("@"):
            uname = identifier.removeprefix("@")
            return get_markdown_decoration().link(content, f"https://t.me/{self.unescape_mdv2(uname)}")
        uid = str(identifier)
        return get_markdown_decoration().link(content, f"tg://user?id={uid}")

    @renders(Emoji)
    def render_emoji(self, fallback: str, identifier: str | None) -> str | None:
        if identifier is None:
            return fallback
        return get_markdown_decoration().custom_emoji(fallback, identifier)

    @renders(Time)
    def render_time(self, dt: datetime | int, fmt: str | None, text: str | None) -> str:
        visible = text or self.escape(format_time_fallback(dt, fmt, None))
        unix_time = dt if isinstance(dt, int) else int(dt.timestamp())
        params = {"unix": unix_time}
        if fmt:
            params["format"] = fmt
        return get_markdown_decoration().date_time(visible, unix_time, fmt)

    @renders(Ref)
    def render_ref(self, content: str) -> str | None:
        return content

    @renders(Math)
    def render_math(self, latex: str, node: Math[Any]) -> str | None:
        raw = self.unescape_mdv2(latex).replace("\\", "\\\\").replace("`", "\\`")
        is_block = node.effective_kind is Block
        decoration = get_markdown_decoration()
        return decoration.pre(raw) if is_block else decoration.code(raw)

    # --- Blocks ---
    @renders(Doc)
    def render_doc(self, children: str) -> str:
        return children or ""

    @renders(Paragraph)
    def render_paragraph(self, content: str | None) -> str | None:
        return content

    @renders(Footer)
    def render_footer(self, content: str | None) -> str | None:
        return format_decoration("italic", content, "_\r", "_\r")

    @renders(Heading)
    def render_heading(self, content: str | None) -> str | None:
        return format_decoration("bold", content, "*")

    @renders(Anchor)
    def render_anchor(self) -> None:
        return None

    @renders(Section)
    def render_section(self, children: str, title: str | None, open: bool | None) -> str:
        if open is False:
            inner = f"{format_decoration('bold', title, '*')}\n{children}" if title else children
            return get_markdown_decoration().expandable_blockquote(inner)
        return f"{format_decoration('bold', title, '*')}\n\n{children}" if title else children

    @renders(List)
    def render_list(self, children: list[tuple[str, bool | None]], ordered: bool, start: int) -> str:
        decoration = get_markdown_decoration()
        bodies = []
        for body, checked in children:
            if checked is None:
                bodies.append(body)
                continue
            checkbox = decoration.quote("[x]" if checked else "[ ]")
            bodies.append(f"{checkbox} {body}")
        if ordered and start == 1:
            lines = [f"{decoration.quote(f'{index}.')} {body}" for index, body in enumerate(bodies, 1)]
            return "\n".join(lines)
        rows = []
        for index, body in enumerate(bodies):
            marker = f"{start + index}." if ordered else "•"
            rows.append(f"{decoration.quote(marker)} {body}")
        return "\n".join(rows)

    @renders(Quote)
    def render_quote(self, children: str, expandable: bool, credit: str | None) -> str:
        full = (
            f"{children}\n{self.escape('— ')}{format_decoration('italic', credit, '_\r', '_\r')}"
            if credit
            else children
        )
        decoration = get_markdown_decoration()
        return decoration.expandable_blockquote(full) if expandable else decoration.blockquote(full)

    @renders(PullQuote)
    def render_pull_quote(self, content: str | None, credit: str | None) -> str | None:
        if content is None:
            return None
        q = format_decoration("italic", f"{self.escape('«')}{content}{self.escape('»')}", "_\r", "_\r")
        if credit:
            q = f"{q}\n{self.escape('— ')}{credit}"
        return get_markdown_decoration().blockquote(q)

    @renders(CodeBlock)
    def render_code_block(self, code: str, lang: str | None) -> str:
        raw = code.replace("\\", "\\\\").replace("`", "\\`")
        decoration = get_markdown_decoration()
        return decoration.pre_language(raw, lang) if lang else decoration.pre(raw)

    @renders(Table)
    def render_table(self, children: list[list[RenderedCell]], caption: str | None, align: tuple[str, ...]) -> str:
        plain_rows: list[list[RenderedCell]] = [
            [{**c, "text": self.unescape_mdv2(c["text"] or "")} for c in r] for r in children
        ]
        tbl = render_gfm_table(plain_rows, caption=None, align=align).replace("\\", "\\\\").replace("`", "\\`")
        code_blk = get_markdown_decoration().pre(tbl)
        return f"{format_decoration('bold', caption, '*')}\n{code_blk}" if caption else code_blk

    @renders(Media)
    def render_media(self, src: str, kind: str, caption: str | None) -> str:
        label = self.escape(f"[{kind}]")
        link = get_markdown_decoration().link(label, self.unescape_mdv2(src))
        return f"{link}\n{caption}" if caption else link

    @renders(Gallery)
    def render_gallery(self, media: list[str], caption: str | None) -> str:
        joined = "\n".join(media)
        return f"{joined}\n{caption}" if caption else joined

    @renders(Map)
    def render_map(self, coords: tuple[float, float], zoom: int, caption: str | None) -> str:
        lat, lon = coords
        url = f"https://maps.google.com/?q={lat},{lon}&z={zoom}"
        label = caption or self.escape(f"{lat}, {lon}")
        return get_markdown_decoration().link(label, url)

    @renders(Buttons)
    def render_buttons(self, buttons: list[tuple[str, str | None, Button]]) -> str:
        decoration = get_markdown_decoration()
        parts = [
            decoration.link(label, self.unescape_mdv2(url)) if url else f"\\[{label}\\]" for label, url, _ in buttons
        ]
        return " ".join(parts)
