from datetime import datetime
from typing import Any

from textcompose.core.node import Block, Kind, Node
from textcompose.core.policy import DEFAULT_POLICY, Policy
from textcompose.core.registry import renders
from textcompose.core.runtime.frame import Frame
from textcompose.nodes.blocks import (
    Button,
    Buttons,
    CodeBlock,
    Footer,
    Heading,
    List,
    Map,
    Media,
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
    Spoiler,
    Strike,
    Time,
    Underline,
)
from textcompose.targets.html import element, escape_attribute, escape_text, fragment
from textcompose.targets.telegram import _shared
from textcompose.targets.text import (
    TextFormat,
    format_time_fallback,
    render_gfm_table,
    render_text_list,
)


class TelegramHTML(TextFormat):
    """Telegram-compatible HTML format (`<b>`, `<i>`, `<u>`, `<s>`, `<tg-spoiler>`, `<code>`, `<pre>`, `<blockquote expandable>`)."""

    parse_mode = "HTML"
    accepts_html_markup = True

    def __init__(self, *, block_sep: str = "\n\n", escape: bool = True, policy: Policy | None = None) -> None:
        super().__init__(block_sep=block_sep, policy=policy)
        self._escape_enabled = escape

    def escape(self, text: str) -> str:
        return escape_text(text) if self._escape_enabled else text

    def escape_param(self, text: str) -> str:
        return escape_attribute(text) if self._escape_enabled else text

    def truncate_result(self, result: str, max_chars: int) -> str:
        from textcompose.targets._internal.truncation import truncate_html

        return truncate_html(result, max_chars, escape_text)

    def compile_static_root(self, root: Any, policy: Policy) -> str | None:
        if type(self) is TelegramHTML and policy is DEFAULT_POLICY and not policy.disallowed_inside:
            from textcompose.targets.telegram import _dom

            return _dom.compile_literal_html(self, root)
        return None

    def pack_root(self, value: Any, root_kind: type[Kind] | None, frame: Frame) -> str:
        markup = super().pack_root(value, root_kind, frame)
        if not markup:
            return markup
        if not self._escape_enabled:
            return markup
        return fragment(markup)

    _frame_independent_pack_root = pack_root

    def render_divider_block(self, node: Node[Any], *, inside_quote: bool = False) -> str:
        return "———" if inside_quote else "──────────"

    # --- Inline ---
    @renders(Bold)
    def render_bold(self, content: str | None) -> str | None:
        return element("b", content)

    @renders(Italic)
    def render_italic(self, content: str | None) -> str | None:
        return element("i", content)

    @renders(Underline)
    def render_underline(self, content: str | None) -> str | None:
        return element("u", content)

    @renders(Strike)
    def render_strike(self, content: str | None) -> str | None:
        return element("s", content)

    @renders(Spoiler)
    def render_spoiler(self, content: str | None) -> str | None:
        return element("tg-spoiler", content)

    @renders(Mark)
    def render_mark(self, content: str | None) -> str | None:
        return element("b", content)

    render_sub_sup = _shared.render_sub_sup

    @renders(Code)
    def render_code(self, content: str | None) -> str | None:
        return element("code", content)

    render_button = _shared.render_button

    @renders(Link)
    def render_link(self, content: str | None, url: str) -> str | None:
        if url.startswith("#"):
            return content
        return element("a", content, attrs={"href": url})

    @renders(Mention)
    def render_mention(self, content: str | None, identifier: int | str | None) -> str | None:
        if identifier is None:
            return content
        if isinstance(identifier, str) and identifier.startswith("@"):
            uname = identifier.removeprefix("@")
            return element("a", content, attrs={"href": f"https://t.me/{uname}"})
        uid = str(identifier)
        return element("a", content, attrs={"href": f"tg://user?id={uid}"})

    @renders(Emoji)
    def render_emoji(self, fallback: str | None, identifier: str | None) -> str | None:
        if identifier is None:
            return fallback
        return element("tg-emoji", fallback, attrs={"emoji-id": identifier})

    @renders(Time)
    def render_time(self, dt: datetime | int, fmt: str | None, text: str | None) -> str:
        unix_ts = dt if isinstance(dt, int) else int(dt.timestamp())
        visible = text or self.escape(format_time_fallback(dt, fmt, None))
        attrs = {"unix": str(unix_ts)}
        if fmt:
            attrs["format"] = fmt
        return element("tg-time", visible, attrs=attrs)

    render_ref = _shared.render_ref

    @renders(Math)
    def render_math(self, latex: str | None, node: Math[Any]) -> str | None:
        is_block = node.effective_kind is Block
        return element("pre" if is_block else "code", latex)

    # --- Blocks ---
    render_doc = _shared.render_doc
    render_paragraph = _shared.render_paragraph

    @renders(Footer)
    def render_footer(self, content: str | None) -> str | None:
        return element("i", content)

    @renders(Heading)
    def render_heading(self, content: str | None) -> str | None:
        return element("b", content)

    render_anchor = _shared.render_anchor

    @renders(Section)
    def render_section(self, children: str, title: str | None, open: bool | None) -> str:
        if open is False:
            inner = f"{element('b', title)}\n{children}" if title else children
            return element("blockquote", inner, attrs={"expandable": ""})
        return fragment(f"{element('b', title)}\n\n{children}") if title else children

    @renders(List)
    def render_list(self, children: list[tuple[str, bool | None]], ordered: bool, style: str, start: int) -> str:
        return render_text_list(children, ordered=ordered, style=style, start=start, bullet="•")

    @renders(Quote)
    def render_quote(self, children: str, expandable: bool, credit: str | None) -> str:
        inner = f"{children}\n— {element('i', credit)}" if credit else children
        attrs = {"expandable": ""} if expandable else None
        return element("blockquote", inner, attrs=attrs)

    @renders(PullQuote)
    def render_pull_quote(self, content: str | None, credit: str | None) -> str | None:
        inner = f"{element('i', f'«{content}»')}\n— {credit}" if credit else element("i", f"«{content}»")
        return element("blockquote", inner)

    @renders(CodeBlock)
    def render_code_block(self, code: str, lang: str | None) -> str:
        escaped_code = self.escape(code)
        if lang:
            code = element("code", escaped_code, attrs={"class": f"language-{lang}"})
            return element("pre", code)
        return element("pre", escaped_code)

    @renders(Table)
    def render_table(self, children: list[list[RenderedCell]], caption: str | None, align: tuple[str, ...]) -> str:
        plain_rows: list[list[RenderedCell]] = [[{**c, "text": (c["text"] or "")} for c in r] for r in children]
        ascii_tbl = render_gfm_table(plain_rows, caption=None, align=align)
        pre = element("pre", ascii_tbl)
        return f"{element('b', caption)}\n{pre}" if caption else pre

    @renders(Media)
    def render_media(self, src: str, kind: str, caption: str | None) -> str:
        label = self.escape(kind)
        link = element("a", f"[{label}]", attrs={"href": src})
        return f"{link}\n{caption}" if caption else link

    render_gallery = _shared.render_gallery

    @renders(Map)
    def render_map(self, coords: tuple[float, float], zoom: int, caption: str | None) -> str:
        lat, lon = coords
        url = f"https://maps.google.com/?q={lat},{lon}&z={zoom}"
        label = caption or self.escape(f"📍 {lat}, {lon}")
        return element("a", label, attrs={"href": url})

    @renders(Buttons)
    def render_buttons(self, buttons: list[tuple[str, str | None, Button]]) -> str:
        parts = [element("a", f"[{label}]", attrs={"href": url}) if url else f"[{label}]" for label, url, _ in buttons]
        return " ".join(parts)
