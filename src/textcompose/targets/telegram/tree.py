import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from typing import Any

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


class CustomLeaf(ABC):
    """Target-specific leaf node (such as `TelegramHTML`'s `RawHTML`) participating in tree budgets."""

    __slots__ = ()

    @property
    @abstractmethod
    def visible_text(self) -> str:
        """Unescaped visible text represented by this leaf."""

    @property
    @abstractmethod
    def visible_utf16(self) -> int:
        """Visible length in UTF-16 code units."""

    @abstractmethod
    def indent_lines(self, indent: str) -> CustomLeaf | None:
        """Return a copy with continuation lines indented by `indent`."""

    @abstractmethod
    def truncate_with_ellipsis(self, budget: int) -> CustomLeaf | None:
        """Truncate to `budget` visible UTF-16 code units and embed `'…'`, or return `None` if nothing fits."""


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

    @property
    def is_atomic(self) -> bool:
        return self.kind == "custom_emoji"


type TelegramNode = str | Span | CustomLeaf | list[TelegramNode] | None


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
    if isinstance(node, CustomLeaf):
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
    if isinstance(node, CustomLeaf):
        return node.indent_lines(indent)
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
    if isinstance(node, CustomLeaf):
        return node.visible_utf16
    if isinstance(node, list):
        total = 0
        for part in node:
            total += count_telegram_tree_chars(part)
        return total
    return 0


def _append_ellipsis(node: TelegramNode) -> TelegramNode:
    """Append `'…'` inside the last non-atomic text leaf of `node`."""
    if type(node) is str:
        return node + "…"
    if isinstance(node, Span):
        if node.is_atomic:
            return [node, "…"]
        return replace(node, content=_append_ellipsis(node.content))
    if isinstance(node, list) and node:
        last = node[-1]
        if type(last) is str:
            return [*node[:-1], last + "…"]
        if isinstance(last, Span) and not last.is_atomic:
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
            if cur.is_atomic:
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
        if isinstance(cur, CustomLeaf):
            if cur.visible_utf16 <= remaining:
                remaining -= cur.visible_utf16
                return cur
            cut_leaf = cur.truncate_with_ellipsis(remaining)
            remaining = 0
            if cut_leaf is None:
                return None
            ellipsis_embedded = True
            return cut_leaf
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
