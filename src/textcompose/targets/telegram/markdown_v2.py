import re
from typing import Any
from urllib.parse import urlencode

from textcompose.core.errors import RenderError
from textcompose.core.node import Kind
from textcompose.core.runtime.frame import Frame
from textcompose.targets.telegram.base import TelegramTarget
from textcompose.targets.telegram.tree import CustomLeaf, Span, TelegramNode, tree_plain_text

__all__ = [
    "TelegramMarkdownV2",
    "serialize_telegram_markdown_v2",
]

_MDV2_ESCAPE_RE = re.compile(r"([_*\[\]()~`>#+\-=|{}.!\\])")
_INVALID_PRE_LANG_RE = re.compile(r"[\s\x00`]")


def _escape_mdv2_text(value: str) -> str:
    return _MDV2_ESCAPE_RE.sub(r"\\\1", value)


def _escape_mdv2_code(value: str) -> str:
    return value.replace("\\", "\\\\").replace("`", "\\`")


def _escape_mdv2_url(url: str) -> str:
    return url.replace("\\", "\\\\").replace(")", "\\)")


def _quote_mdv2_lines(value: str, *, expandable: bool) -> str:
    body, newline = (value[:-1], "\n") if value.endswith("\n") else (value, "")
    quoted = "\n".join(f">{line}" for line in body.split("\n")) if body else ""
    suffix = "||" if expandable else ""
    return f"{quoted}{suffix}{newline}"


def serialize_telegram_markdown_v2(node: TelegramNode) -> str:
    """Serialize a `TelegramNode` tree into Telegram `MarkdownV2` without any external dependency."""
    if node is None or node == "":
        return ""
    if type(node) is str:
        return _escape_mdv2_text(node)

    def render(cur: TelegramNode) -> str:
        if cur is None:
            return ""
        if type(cur) is str:
            return _escape_mdv2_text(cur) if cur else ""
        if isinstance(cur, list):
            return "".join(render(part) for part in cur)
        if isinstance(cur, Span):
            kind = cur.kind
            if kind == "bold":
                inner = render(cur.content)
                return f"*{inner}*" if inner else ""
            if kind == "italic":
                inner = render(cur.content)
                return f"_\r{inner}_\r" if inner else ""
            if kind == "underline":
                inner = render(cur.content)
                return f"__\r{inner}__\r" if inner else ""
            if kind == "strikethrough":
                inner = render(cur.content)
                return f"~{inner}~" if inner else ""
            if kind == "spoiler":
                inner = render(cur.content)
                return f"||{inner}||" if inner else ""
            if kind == "code":
                raw = _escape_mdv2_code(tree_plain_text(cur.content))
                return f"`{raw}`" if raw else ""
            if kind == "pre":
                raw = _escape_mdv2_code(tree_plain_text(cur.content))
                if not raw:
                    return ""
                lang = cur.language
                if lang and not _INVALID_PRE_LANG_RE.search(lang):
                    return f"```{lang}\n{raw}\n```"
                return f"```\n{raw}\n```"
            if kind == "text_link":
                inner = render(cur.content)
                if not inner:
                    return ""
                return f"[{inner}]({_escape_mdv2_url(cur.url or '')})"
            if kind == "custom_emoji":
                inner = render(cur.content)
                if not inner:
                    return ""
                url = _escape_mdv2_url(f"tg://emoji?id={cur.custom_emoji_id or ''}")
                return f"![{inner}]({url})"
            if kind == "date_time":
                inner = render(cur.content)
                if not inner:
                    return ""
                params: dict[str, str] = {"unix": str(cur.unix_time if cur.unix_time is not None else 0)}
                if cur.date_time_format:
                    params["format"] = cur.date_time_format
                url = _escape_mdv2_url(f"tg://time?{urlencode(params)}")
                return f"![{inner}]({url})"
            if kind == "blockquote":
                inner = render(cur.content)
                return _quote_mdv2_lines(inner, expandable=False) if inner else ""
            if kind == "expandable_blockquote":
                inner = render(cur.content)
                return _quote_mdv2_lines(inner, expandable=True) if inner else ""
            return render(cur.content)
        if isinstance(cur, CustomLeaf):
            raise RenderError(f"{type(cur).__name__} cannot be rendered in TelegramMarkdownV2")
        return _escape_mdv2_text(str(cur))

    return render(node)


class TelegramMarkdownV2(TelegramTarget[str]):
    """Telegram `MarkdownV2` string format with spec-compliant character and URL escaping."""

    parse_mode = "MarkdownV2"

    def pack_root(self, value: Any, root_kind: type[Kind] | None, frame: Frame) -> str:
        return serialize_telegram_markdown_v2(value)

    _frame_independent_pack_root = pack_root


TelegramMarkdownV2._default_instance = TelegramMarkdownV2()
