import html as stdlib_html
from typing import Any

import html5lib

from textcompose.core.node import Kind
from textcompose.core.runtime.frame import Frame
from textcompose.targets.telegram.base import TelegramTarget
from textcompose.targets.telegram.tree import (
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
    fragment = html5lib.parseFragment(cleaned, treebuilder="etree", namespaceHTMLElements=False)
    return utf16_len("".join(fragment.itertext()))


def serialize_telegram_html(node: TelegramNode) -> str:
    """Serialize a `TelegramNode` tree into Telegram-compatible HTML in a single linear pass."""
    if node is None or node == "":
        return ""
    if type(node) is str:
        return _escape_html_text(node)

    out: list[str] = []

    def walk(cur: TelegramNode) -> None:
        if cur is None:
            return
        if type(cur) is str:
            if cur:
                out.append(_escape_html_text(cur))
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
                    lang = _escape_html_attr(cur.language)
                    out.append(f'<pre><code class="language-{lang}">{raw_code}</code></pre>')
                else:
                    out.append(f"<pre>{raw_code}</pre>")
            elif kind == "text_link":
                href = _escape_html_attr(cur.url or "")
                out.append(f'<a href="{href}">')
                walk(cur.content)
                out.append("</a>")
            elif kind == "custom_emoji":
                eid = _escape_html_attr(cur.custom_emoji_id or "")
                out.append(f'<tg-emoji emoji-id="{eid}">')
                walk(cur.content)
                out.append("</tg-emoji>")
            elif kind == "date_time":
                ts = str(cur.unix_time if cur.unix_time is not None else 0)
                if cur.date_time_format:
                    fmt = _escape_html_attr(cur.date_time_format)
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

    def pack_root(self, value: Any, root_kind: type[Kind] | None, frame: Frame) -> str:
        return serialize_telegram_html(value)

    _frame_independent_pack_root = pack_root


TelegramHTML._default_instance = TelegramHTML()
