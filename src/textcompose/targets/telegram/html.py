import html as stdlib_html
from typing import Any

from lxml import html as lxml_html

from textcompose.core.node import Kind
from textcompose.core.policy import Policy
from textcompose.core.runtime.frame import Frame
from textcompose.targets.telegram.base import TelegramTarget
from textcompose.targets.telegram.tree import (
    RawHTML,
    Span,
    TelegramNode,
    clean_telegram_text,
    tree_plain_text,
    utf16_len,
)

__all__ = [
    "TelegramHTML",
    "count_telegram_html_chars",
    "serialize_telegram_html",
]

_SIMPLE_HTML_TAGS: dict[str, str] = {
    "bold": "b",
    "italic": "i",
    "underline": "u",
    "strikethrough": "s",
    "spoiler": "tg-spoiler",
    "blockquote": "blockquote",
}


def _escape_html_text(value: str) -> str:
    return stdlib_html.escape(value, quote=False)


def _escape_html_attr(value: str) -> str:
    return stdlib_html.escape(value, quote=True)


def count_telegram_html_chars(markup: str) -> int:
    """Count visible characters in Telegram HTML markup using UTF-16 code units."""
    if not markup:
        return 0
    cleaned = clean_telegram_text(markup)
    if not cleaned:
        return 0
    text = lxml_html.fromstring(f"<tc-fragment>{cleaned}</tc-fragment>").text_content()
    return utf16_len(text)


def serialize_telegram_html(node: TelegramNode, *, escape_attrs: bool = True) -> str:
    """Serialize a `TelegramNode` tree into Telegram-compatible HTML in a single linear pass."""
    if node is None or node == "":
        return ""
    if type(node) is str:
        return _escape_html_text(node)

    out: list[str] = []
    attr_esc = _escape_html_attr if escape_attrs else (lambda s: s)

    def walk(cur: TelegramNode) -> None:
        if cur is None:
            return
        if type(cur) is str:
            if cur:
                out.append(_escape_html_text(cur))
            return
        if isinstance(cur, RawHTML):
            out.append(cur.markup)
            return
        if isinstance(cur, list):
            for part in cur:
                walk(part)
            return
        if isinstance(cur, Span):
            kind = cur.kind
            if simple_tag := _SIMPLE_HTML_TAGS.get(kind):
                out.append(f"<{simple_tag}>")
                walk(cur.content)
                out.append(f"</{simple_tag}>")
            elif kind == "expandable_blockquote":
                out.append("<blockquote expandable>")
                walk(cur.content)
                out.append("</blockquote>")
            elif kind == "code":
                out.append("<code>")
                out.append(_escape_html_text(tree_plain_text(cur.content)))
                out.append("</code>")
            elif kind == "pre":
                raw_code = _escape_html_text(tree_plain_text(cur.content))
                if cur.language:
                    lang = attr_esc(cur.language)
                    out.append(f'<pre><code class="language-{lang}">{raw_code}</code></pre>')
                else:
                    out.append(f"<pre>{raw_code}</pre>")
            elif kind == "text_link":
                href = attr_esc(cur.url or "")
                out.append(f'<a href="{href}">')
                walk(cur.content)
                out.append("</a>")
            elif kind == "custom_emoji":
                eid = attr_esc(cur.custom_emoji_id or "")
                out.append(f'<tg-emoji emoji-id="{eid}">')
                walk(cur.content)
                out.append("</tg-emoji>")
            elif kind == "date_time":
                ts = str(cur.unix_time if cur.unix_time is not None else 0)
                if cur.date_time_format:
                    fmt = attr_esc(cur.date_time_format)
                    out.append(f'<tg-time unix="{ts}" format="{fmt}">')
                else:
                    out.append(f'<tg-time unix="{ts}">')
                walk(cur.content)
                out.append("</tg-time>")
            else:
                walk(cur.content)

    walk(node)
    return "".join(out)


class TelegramHTML(TelegramTarget[str]):
    """Telegram-compatible HTML format (`<b>`, `<i>`, `<u>`, `<s>`, `<tg-spoiler>`, `<code>`, `<pre>`, `<blockquote expandable>`)."""

    parse_mode = "HTML"
    accepts_html_markup = True
    native_types = (Span, RawHTML)

    def __init__(self, *, block_sep: str = "\n\n", escape: bool = True, policy: Policy | None = None) -> None:
        super().__init__(block_sep=block_sep, policy=policy)
        self._escape_enabled = escape

    def escape(self, text: str) -> Any:
        cleaned = clean_telegram_text(text)
        if self._escape_enabled:
            return cleaned
        return RawHTML.from_html(cleaned, sanitize=False)

    def escape_param(self, text: str) -> str:
        return clean_telegram_text(text)

    def render_html_markup(self, markup: str) -> RawHTML | None:
        return RawHTML.from_html(markup, sanitize=self._escape_enabled)

    @staticmethod
    def raw(markup: str, *, sanitize: bool = True) -> RawHTML | None:
        """Create a trusted `RawHTML` leaf for custom `@renders(TelegramHTML)` extensions."""
        return RawHTML.from_html(markup, sanitize=sanitize)

    def pack_root(self, value: Any, root_kind: type[Kind] | None, frame: Frame) -> str:
        return serialize_telegram_html(value, escape_attrs=self._escape_enabled)

    _frame_independent_pack_root = pack_root


TelegramHTML._default_instance = TelegramHTML()
