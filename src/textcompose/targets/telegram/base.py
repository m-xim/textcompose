from datetime import datetime
from typing import Any

from textcompose.core.format import Target
from textcompose.core.node import Block, Node
from textcompose.core.policy import Policy
from textcompose.core.registry import renders
from textcompose.core.runtime.list_markers import format_list_marker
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
from textcompose.targets.telegram.policy import TELEGRAM_POLICY
from textcompose.targets.telegram.tree import (
    Span,
    TelegramNode,
    clean_telegram_text,
    enforce_telegram_limits,
    indent_telegram_lines,
    join_telegram_nodes,
    tree_plain_text,
)
from textcompose.targets.text import format_time_fallback, render_gfm_table


class TelegramTarget[Out](Target[Out]):
    """Shared intermediate-tree base for `TelegramEntities`, `TelegramHTML`, and `TelegramMarkdownV2`."""

    default_policy = TELEGRAM_POLICY
    native_types = (Span,)

    def __init__(self, *, block_sep: str = "\n\n", policy: Policy | None = None) -> None:
        super().__init__(policy=policy)
        self.block_sep = block_sep

    def escape(self, text: str) -> Any:
        return clean_telegram_text(text)

    def escape_param(self, text: str) -> str:
        return clean_telegram_text(text)

    def join_inline(self, parts: list[Any], sep: str = "") -> TelegramNode:
        return join_telegram_nodes(parts, sep)

    def join_blocks(self, blocks: list[Any]) -> TelegramNode:
        return join_telegram_nodes(blocks, self.block_sep)

    def apply_limits(self, result: Any, policy: Policy) -> TelegramNode:
        return enforce_telegram_limits(result, policy)

    _frame_independent_apply_limits = apply_limits

    def render_divider_block(self, node: Node[Any], *, inside_quote: bool = False) -> str:
        return "———" if inside_quote else "──────────"

    # --- Inline ---
    @renders(Bold, Mark)
    def render_bold(self, content: TelegramNode) -> TelegramNode:
        return None if content is None else Span("bold", content)

    @renders(Italic)
    def render_italic(self, content: TelegramNode) -> TelegramNode:
        return None if content is None else Span("italic", content)

    @renders(Underline)
    def render_underline(self, content: TelegramNode) -> TelegramNode:
        return None if content is None else Span("underline", content)

    @renders(Strike)
    def render_strike(self, content: TelegramNode) -> TelegramNode:
        return None if content is None else Span("strikethrough", content)

    @renders(Spoiler)
    def render_spoiler(self, content: TelegramNode) -> TelegramNode:
        return None if content is None else Span("spoiler", content)

    @renders(Sub, Sup, Ref)
    def render_passthrough_inline(self, content: TelegramNode) -> TelegramNode:
        return content

    @renders(Code)
    def render_code(self, content: TelegramNode) -> TelegramNode:
        return None if content is None else Span("code", content)

    @renders(Button)
    def render_button(self, text: TelegramNode, url: str | None) -> TelegramNode:
        return self.render_link(text, url) if url else text

    @renders(Link)
    def render_link(self, content: TelegramNode, url: str) -> TelegramNode:
        if content is None or url.startswith("#"):
            return content
        return Span("text_link", content, url=url)

    @renders(Mention)
    def render_mention(self, content: TelegramNode, identifier: int | str | None) -> TelegramNode:
        if content is None or identifier is None:
            return content
        if isinstance(identifier, str) and identifier.startswith("@"):
            uname = identifier.removeprefix("@")
            return Span("text_link", content, url=f"https://t.me/{uname}")
        return Span("text_link", content, url=f"tg://user?id={identifier}")

    @renders(Emoji)
    def render_emoji(self, fallback: TelegramNode, identifier: str | None) -> TelegramNode:
        if fallback is None or identifier is None:
            return fallback
        return Span("custom_emoji", tree_plain_text(fallback), custom_emoji_id=identifier, atomic=True)

    @renders(Time)
    def render_time(self, dt: datetime | int, fmt: str | None, text: TelegramNode) -> TelegramNode:
        unix_ts = dt if isinstance(dt, int) else int(dt.timestamp())
        visible = text if text is not None else self.escape(format_time_fallback(dt, fmt, None))
        return Span("date_time", visible, unix_time=unix_ts, date_time_format=fmt or None)

    @renders(Math)
    def render_math(self, latex: TelegramNode, node: Math[Any]) -> TelegramNode:
        if latex is None:
            return None
        kind = "pre" if node.effective_kind is Block else "code"
        return Span(kind, tree_plain_text(latex))

    # --- Blocks ---
    @renders(Doc)
    def render_doc(self, children: TelegramNode) -> TelegramNode:
        return children if children is not None else ""

    @renders(Paragraph)
    def render_paragraph(self, content: TelegramNode) -> TelegramNode:
        return content

    @renders(Footer)
    def render_footer(self, content: TelegramNode) -> TelegramNode:
        return None if content is None else Span("italic", content)

    @renders(Heading)
    def render_heading(self, content: TelegramNode) -> TelegramNode:
        return None if content is None else Span("bold", content)

    @renders(Anchor)
    def render_anchor(self) -> None:
        return None

    @renders(Section)
    def render_section(self, children: TelegramNode, title: TelegramNode, open: bool | None) -> TelegramNode:
        if open is False:
            inner = join_telegram_nodes([Span("bold", title), "\n", children]) if title is not None else children
            return None if inner is None else Span("expandable_blockquote", inner)
        return join_telegram_nodes([Span("bold", title), "\n\n", children]) if title is not None else children

    @renders(List)
    def render_list(
        self,
        children: list[tuple[TelegramNode, bool | None]],
        ordered: bool,
        style: str,
        start: int,
    ) -> TelegramNode:
        items: list[TelegramNode] = []
        for idx, (body, checked) in enumerate(children):
            marker = format_list_marker(
                index=start + idx,
                ordered=ordered,
                style=style,
                checked=checked,
                bullet="•",
            )
            prefix = self.escape(f"{marker} ")
            indented = indent_telegram_lines(body, " " * (len(marker) + 1))
            items.append(join_telegram_nodes([prefix, indented]))
        return join_telegram_nodes(items, "\n")

    @renders(Quote)
    def render_quote(self, children: TelegramNode, expandable: bool, credit: TelegramNode) -> TelegramNode:
        inner = (
            join_telegram_nodes([children, self.escape("\n— "), Span("italic", credit)])
            if credit is not None
            else children
        )
        if inner is None:
            return None
        return Span("expandable_blockquote" if expandable else "blockquote", inner)

    @renders(PullQuote)
    def render_pull_quote(self, content: TelegramNode, credit: TelegramNode) -> TelegramNode:
        if content is None:
            return None
        quoted = Span("italic", join_telegram_nodes([self.escape("«"), content, self.escape("»")]))
        inner = join_telegram_nodes([quoted, self.escape("\n— "), credit]) if credit is not None else quoted
        return Span("blockquote", inner)

    @renders(CodeBlock)
    def render_code_block(self, code: str, lang: str | None) -> TelegramNode:
        cleaned = clean_telegram_text(code)
        if not cleaned:
            return None
        return Span("pre", cleaned, language=lang or None)

    @renders(Table)
    def render_table(
        self,
        children: list[list[RenderedCell]],
        caption: TelegramNode,
        align: tuple[str, ...],
    ) -> TelegramNode:
        plain_rows: list[list[RenderedCell]] = [
            [{**cell, "text": tree_plain_text(cell["text"])} for cell in row] for row in children
        ]
        ascii_tbl = render_gfm_table(plain_rows, caption=None, align=align)
        pre = Span("pre", ascii_tbl)
        return join_telegram_nodes([Span("bold", caption), "\n", pre]) if caption is not None else pre

    @renders(Media)
    def render_media(self, src: str, kind: str, caption: TelegramNode) -> TelegramNode:
        link = Span("text_link", self.escape(f"[{kind}]"), url=src)
        return join_telegram_nodes([link, "\n", caption]) if caption is not None else link

    @renders(Gallery)
    def render_gallery(self, media: list[TelegramNode], caption: TelegramNode) -> TelegramNode:
        joined = join_telegram_nodes(media, "\n")
        return join_telegram_nodes([joined, "\n", caption]) if caption is not None else joined

    @renders(Map)
    def render_map(self, coords: tuple[float, float], zoom: int, caption: TelegramNode) -> TelegramNode:
        lat, lon = coords
        url = f"https://maps.google.com/?q={lat},{lon}&z={zoom}"
        label = caption if caption is not None else self.escape(f"📍 {lat}, {lon}")
        return Span("text_link", label, url=url)

    @renders(Buttons)
    def render_buttons(self, buttons: list[tuple[TelegramNode, str | None, Button]]) -> TelegramNode:
        parts: list[TelegramNode] = []
        for label, url, _ in buttons:
            bracketed = join_telegram_nodes([self.escape("["), label, self.escape("]")])
            parts.append(Span("text_link", bracketed, url=url) if url else bracketed)
        return join_telegram_nodes(parts, self.escape(" "))
