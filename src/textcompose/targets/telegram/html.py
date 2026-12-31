import html as stdlib_html
from dataclasses import dataclass
from typing import Any

from lxml import html as lxml_html

from textcompose.core.node import Kind
from textcompose.core.policy import Policy
from textcompose.core.runtime.frame import Frame
from textcompose.targets.telegram.base import TelegramTarget
from textcompose.targets.telegram.tree import (
    CustomLeaf,
    Span,
    TelegramNode,
    clean_telegram_text,
    slice_utf16,
    tree_plain_text,
    utf16_len,
)

__all__ = [
    "RawHTML",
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


def _serialize_fragment(root: lxml_html.HtmlElement) -> str:
    rendered = lxml_html.tostring(root, encoding="unicode", with_tail=False)
    return rendered[13:-14] if root.tag == "tc-fragment" else rendered


@dataclass(frozen=True, slots=True)
class RawHTML(CustomLeaf):
    """Sanitized or trusted HTML fragment leaf belonging strictly to `TelegramHTML`."""

    markup: str
    _visible_text: str
    _visible_utf16: int

    @property
    def visible_text(self) -> str:
        return self._visible_text

    @property
    def visible_utf16(self) -> int:
        return self._visible_utf16

    @classmethod
    def from_html(cls, markup: str, *, sanitize: bool = True) -> RawHTML | None:
        cleaned = clean_telegram_text(markup)
        if not cleaned:
            return None
        root = lxml_html.fromstring(f"<tc-fragment>{cleaned}</tc-fragment>")
        visible = root.text_content()
        normalized = _serialize_fragment(root) if sanitize else cleaned
        if not normalized:
            return None
        return cls(markup=normalized, _visible_text=visible, _visible_utf16=utf16_len(visible))

    def indent_lines(self, indent: str) -> RawHTML | None:
        if "\n" not in self.markup:
            return self
        return RawHTML.from_html(self.markup.replace("\n", f"\n{indent}"), sanitize=False)

    def truncate_with_ellipsis(self, budget: int) -> RawHTML | None:
        if budget <= 0:
            return None
        root = lxml_html.fromstring(f"<tc-fragment>{self.markup}</tc-fragment>")
        remaining = budget
        last: tuple[lxml_html.HtmlElement, str] | None = None

        def append_text(
            parent: lxml_html.HtmlElement, prev: lxml_html.HtmlElement | None, text: str
        ) -> tuple[lxml_html.HtmlElement, str]:
            if prev is None:
                parent.text = (parent.text or "") + text
                return (parent, "text")
            prev.tail = (prev.tail or "") + text
            return (prev, "tail")

        def walk(el: lxml_html.HtmlElement) -> bool:
            nonlocal remaining, last
            if el.tag == "tg-emoji":
                emoji_len = utf16_len(el.text_content())
                if emoji_len == 0:
                    return False
                if emoji_len > remaining:
                    remaining = 0
                    return False
                remaining -= emoji_len
                last = (el, "tail")
                return True

            kept = False
            if el.text:
                orig = el.text
                cut, used = slice_utf16(orig, remaining)
                el.text = cut or None
                remaining -= used
                if len(cut) < len(orig):
                    remaining = 0
                if cut:
                    last = (el, "text")
                    kept = True

            prev: lxml_html.HtmlElement | None = None
            for child in list(el):
                tail = child.tail
                child.tail = None
                if isinstance(child.tag, str) and remaining > 0 and walk(child):
                    prev = child
                    kept = True
                else:
                    el.remove(child)
                if tail and remaining > 0:
                    cut, used = slice_utf16(tail, remaining)
                    remaining -= used
                    if len(cut) < len(tail):
                        remaining = 0
                    if cut:
                        last = append_text(el, prev, cut)
                        kept = True
            return kept

        walk(root)
        if last is None:
            return None
        target_el, field = last
        setattr(target_el, field, (getattr(target_el, field) or "") + "…")
        serialized = _serialize_fragment(root)
        visible = root.text_content()
        return RawHTML(markup=serialized, _visible_text=visible, _visible_utf16=utf16_len(visible))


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

    def serialize_html_fragment(self, value: Any) -> str:
        return serialize_telegram_html(value, escape_attrs=self._escape_enabled)

    @staticmethod
    def raw(markup: str, *, sanitize: bool = True) -> RawHTML | None:
        """Create a trusted `RawHTML` leaf for custom `@renders(TelegramHTML)` extensions."""
        return RawHTML.from_html(markup, sanitize=sanitize)

    def pack_root(self, value: Any, root_kind: type[Kind] | None, frame: Frame) -> str:
        return serialize_telegram_html(value, escape_attrs=self._escape_enabled)

    _frame_independent_pack_root = pack_root


TelegramHTML._default_instance = TelegramHTML()
