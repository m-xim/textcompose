import re
from dataclasses import dataclass, replace
from typing import Any

from lxml import html

from textcompose.core.errors import LimitError
from textcompose.core.policy import Policy
from textcompose.targets.telegram.types import TelegramEntityType

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def clean_telegram_text(value: str) -> str:
    if "\r" in value:
        value = value.replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROL_CHARS_RE.sub("", value)


def utf16_len(text: str) -> int:
    """Return length of `text` in UTF-16 code units (Telegram Bot API unit)."""
    if text.isascii():
        return len(text)
    return len(text.encode("utf-16-le")) // 2


def slice_utf16(text: str, budget: int) -> tuple[str, int]:
    """Return `(prefix, used_utf16)` fitting in `budget` UTF-16 code units without splitting code points."""
    if budget <= 0 or not text:
        return "", 0
    if text.isascii():
        cut = text[:budget]
        return cut, len(cut)
    used = 0
    for idx, char in enumerate(text):
        width = 2 if ord(char) > 0xFFFF else 1
        if used + width > budget:
            return text[:idx], used
        used += width
    return text, used


def _serialize_fragment(root: html.HtmlElement) -> str:
    rendered = html.tostring(root, encoding="unicode", with_tail=False)
    return rendered[13:-14] if root.tag == "tc-fragment" else rendered


@dataclass(frozen=True, slots=True)
class RawHTML:
    """Sanitized or trusted HTML fragment leaf used only by `TelegramHTML`."""

    markup: str
    visible_text: str
    visible_utf16: int

    @classmethod
    def from_html(cls, markup: str, *, sanitize: bool = True) -> RawHTML | None:
        cleaned = clean_telegram_text(markup)
        if not cleaned:
            return None
        root = html.fromstring(f"<tc-fragment>{cleaned}</tc-fragment>")
        visible = root.text_content()
        normalized = _serialize_fragment(root) if sanitize else cleaned
        if not normalized:
            return None
        return cls(markup=normalized, visible_text=visible, visible_utf16=utf16_len(visible))


@dataclass(frozen=True, slots=True)
class Span:
    """Structured Telegram formatting / entity span."""

    kind: TelegramEntityType
    content: TelegramNode
    url: str | None = None
    language: str | None = None
    custom_emoji_id: str | None = None
    unix_time: int | None = None
    date_time_format: str | None = None
    atomic: bool = False


type TelegramNode = str | Span | RawHTML | list[TelegramNode] | None


def join_telegram_nodes(parts: list[Any], sep: str = "") -> TelegramNode:
    """Flatten `TelegramNode` sequences and coalesce adjacent plain `str` segments."""
    if not parts:
        return None
    if len(parts) == 1 and not isinstance(parts[0], list):
        single = parts[0]
        return None if single is None or single == "" else single
    flat: list[Any] = []
    for idx, part in enumerate(parts):
        if idx > 0 and sep:
            flat.append(sep)
        if isinstance(part, list):
            flat.extend(part)
        else:
            flat.append(part)

    merged: list[TelegramNode] = []
    for item in flat:
        if item is None or item == "":
            continue
        if type(item) is str and merged and type(merged[-1]) is str:
            merged[-1] = merged[-1] + item
        else:
            merged.append(item)

    if not merged:
        return None
    if len(merged) == 1:
        return merged[0]
    return merged


def tree_plain_text(node: TelegramNode) -> str:
    """Extract unescaped visible text from a `TelegramNode`."""
    if node is None:
        return ""
    if type(node) is str:
        return node
    if isinstance(node, Span):
        return tree_plain_text(node.content)
    if isinstance(node, RawHTML):
        return node.visible_text
    if isinstance(node, list):
        return "".join(tree_plain_text(part) for part in node)
    return str(node)


def indent_telegram_lines(node: TelegramNode, indent: str) -> TelegramNode:
    """Indent continuation lines inside `node` while preserving `Span` wrappers."""
    if node is None or not indent:
        return node
    if type(node) is str:
        return node.replace("\n", f"\n{indent}") if "\n" in node else node
    if isinstance(node, Span):
        return replace(node, content=indent_telegram_lines(node.content, indent))
    if isinstance(node, RawHTML):
        if "\n" not in node.markup:
            return node
        return RawHTML.from_html(node.markup.replace("\n", f"\n{indent}"), sanitize=False)
    if isinstance(node, list):
        return [indent_telegram_lines(part, indent) for part in node]
    return node


def count_telegram_tree_chars(node: TelegramNode) -> int:
    """Count visible characters of `node` in UTF-16 code units without re-parsing."""
    if node is None:
        return 0
    if type(node) is str:
        return utf16_len(node)
    if isinstance(node, Span):
        return count_telegram_tree_chars(node.content)
    if isinstance(node, RawHTML):
        return node.visible_utf16
    if isinstance(node, list):
        total = 0
        for part in node:
            total += count_telegram_tree_chars(part)
        return total
    return 0


def _truncate_raw_html(raw: RawHTML, budget: int) -> tuple[RawHTML | None, int, bool]:
    """Truncate a `RawHTML` leaf to `budget` visible UTF-16 code units, returning `(cut, used, had_any)`."""
    if budget <= 0:
        return None, 0, False
    root = html.fromstring(f"<tc-fragment>{raw.markup}</tc-fragment>")
    remaining = budget
    last: tuple[html.HtmlElement, str] | None = None

    def append_text(parent: html.HtmlElement, prev: html.HtmlElement | None, text: str) -> tuple[html.HtmlElement, str]:
        if prev is None:
            parent.text = (parent.text or "") + text
            return (parent, "text")
        prev.tail = (prev.tail or "") + text
        return (prev, "tail")

    def walk(el: html.HtmlElement) -> bool:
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

        prev: html.HtmlElement | None = None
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
        return None, 0, False
    target_el, field = last
    setattr(target_el, field, (getattr(target_el, field) or "") + "…")
    serialized = _serialize_fragment(root)
    visible = root.text_content()
    return RawHTML(markup=serialized, visible_text=visible, visible_utf16=utf16_len(visible)), budget - remaining, True


def _append_ellipsis(node: TelegramNode) -> TelegramNode:
    """Append `'…'` inside the last non-atomic text leaf of `node`."""
    if type(node) is str:
        return node + "…"
    if isinstance(node, Span):
        if node.atomic:
            return [node, "…"]
        return replace(node, content=_append_ellipsis(node.content))
    if isinstance(node, list) and node:
        last = node[-1]
        if type(last) is str:
            return [*node[:-1], last + "…"]
        if isinstance(last, Span) and not last.atomic:
            return [*node[:-1], replace(last, content=_append_ellipsis(last.content))]
        return [*node, "…"]
    return [node, "…"] if node is not None else "…"


def truncate_telegram_tree(node: TelegramNode, max_chars: int) -> TelegramNode:
    """Truncate `node` to at most `max_chars` visible UTF-16 code units while preserving `Span` wrappers."""
    if max_chars <= 0 or node is None:
        return None
    if count_telegram_tree_chars(node) <= max_chars:
        return node
    if max_chars == 1:
        return "…"

    remaining = max_chars - 1
    ellipsis_embedded = False

    def walk(cur: TelegramNode) -> TelegramNode:
        nonlocal remaining, ellipsis_embedded
        if cur is None or remaining <= 0:
            return None
        if type(cur) is str:
            cut, used = slice_utf16(cur, remaining)
            remaining -= used
            if len(cut) < len(cur):
                remaining = 0
            return cut or None
        if isinstance(cur, Span):
            if cur.atomic:
                span_len = count_telegram_tree_chars(cur.content)
                if span_len == 0:
                    return None
                if span_len > remaining:
                    remaining = 0
                    return None
                remaining -= span_len
                return cur
            inner = walk(cur.content)
            if inner is None or inner == "":
                return None
            return cur if inner is cur.content else replace(cur, content=inner)
        if isinstance(cur, RawHTML):
            if cur.visible_utf16 <= remaining:
                remaining -= cur.visible_utf16
                return cur
            cut_raw, _, ok = _truncate_raw_html(cur, remaining)
            remaining = 0
            if not ok or cut_raw is None:
                return None
            ellipsis_embedded = True
            return cut_raw
        if isinstance(cur, list):
            acc: list[TelegramNode] = []
            for part in cur:
                if remaining <= 0:
                    break
                piece = walk(part)
                if piece is not None and piece != "":
                    acc.append(piece)
            return join_telegram_nodes(acc)
        return None

    trimmed = walk(node)
    if trimmed is None or trimmed == "":
        return "…"
    if ellipsis_embedded:
        return trimmed
    return join_telegram_nodes([_append_ellipsis(trimmed)])


def enforce_telegram_limits(node: TelegramNode, policy: Policy) -> TelegramNode:
    if policy.limit_mode != "ignore" and policy.max_blocks:
        raise ValueError("max_blocks is not supported by Telegram text targets; use TelegramRich for block budgets")
    if policy.limit_mode == "ignore" or policy.max_chars <= 0 or node is None:
        return node
    max_chars = policy.max_chars
    actual = count_telegram_tree_chars(node)
    if actual <= max_chars:
        return node
    if policy.limit_mode == "strict":
        raise LimitError("max_chars", actual, max_chars)
    return truncate_telegram_tree(node, max_chars)
