from typing import Any

from textcompose.targets.telegram_rich.types import (
    InputRichBlockUnion,
    InputRichMessageDict,
    RichBlock,
    RichText,
    RichTextUnion,
)

_FLATTEN_TEXT_BLOCKS = frozenset(("paragraph", "heading", "footer", "pullquote"))
_FLATTEN_QUOTE_BLOCKS = frozenset(("blockquote", "expandable_blockquote"))


def merge_adjacent_strings(parts: list[Any], sep: str = "") -> RichTextUnion | None:
    """Flatten `RichTextUnion` lists and coalesce adjacent plain `str` segments."""
    flat: list[Any] = []
    for idx, part in enumerate(parts):
        if idx > 0 and sep:
            flat.append(sep)
        if isinstance(part, list):
            flat.extend(part)
        else:
            flat.append(part)

    merged: list[Any] = []
    for item in flat:
        if item is None or item == "":
            continue
        if isinstance(item, str) and merged and isinstance(merged[-1], str):
            merged[-1] = merged[-1] + item
        else:
            merged.append(item)

    if not merged:
        return None
    if len(merged) == 1:
        return merged[0]
    return merged


def flatten_rich_blocks_to_inline(value: Any) -> RichTextUnion | None:
    """Convert evaluated `RichBlock`s into an inline `RichTextUnion` stream separated by `'\\n'`."""
    if value is None:
        return None
    if isinstance(value, (str, RichText)):
        return value
    if isinstance(value, dict) and not isinstance(value, RichBlock):
        return value
    if isinstance(value, list):
        if all(not isinstance(x, RichBlock) for x in value):
            return merge_adjacent_strings(value)
        pieces = [p for x in value if (p := flatten_rich_blocks_to_inline(x)) is not None]
        return merge_adjacent_strings(pieces, sep="\n")
    if isinstance(value, RichBlock):
        btype = value.get("type")
        if btype in _FLATTEN_TEXT_BLOCKS:
            return value["text"]
        if btype == "pre":
            return {"type": "code", "text": value["text"]}
        if btype in _FLATTEN_QUOTE_BLOCKS:
            return flatten_rich_blocks_to_inline(value["blocks"])
        if btype == "details":
            body = flatten_rich_blocks_to_inline(value["blocks"])
            return merge_adjacent_strings([{"type": "bold", "text": value["summary"]}, body], sep="\n")
    return str(value)


def rich_text_to_plain(text: RichTextUnion) -> str:
    if isinstance(text, str):
        return text
    if isinstance(text, list):
        return "".join(rich_text_to_plain(part) for part in text)
    if isinstance(text, dict):
        rtype = text.get("type")
        if rtype == "custom_emoji":
            return str(text.get("alternative_text", ""))
        if rtype == "mathematical_expression":
            return str(text.get("expression", ""))
        inner = text.get("text")
        return rich_text_to_plain(inner) if inner is not None else ""
    return ""


def join_rich_blocks(blocks: list[Any]) -> list[InputRichBlockUnion] | None:
    out: list[InputRichBlockUnion] = []
    for blk in blocks:
        if isinstance(blk, list):
            out.extend(item if isinstance(item, RichBlock) else RichBlock(type="paragraph", text=item) for item in blk)
        elif isinstance(blk, RichBlock):
            out.append(blk)
        else:
            out.append(RichBlock(type="paragraph", text=blk))
    return out or None


def pack_rich_root(value: Any) -> InputRichMessageDict:
    if value is None:
        return {"blocks": []}
    if isinstance(value, dict) and not isinstance(value, (RichBlock, RichText)) and "blocks" in value:
        return value
    if isinstance(value, list):
        if value and all(isinstance(x, RichBlock) for x in value):
            return {"blocks": value}
        return {"blocks": [RichBlock(type="paragraph", text=value)]}
    if isinstance(value, RichBlock):
        return {"blocks": [value]}
    return {"blocks": [RichBlock(type="paragraph", text=value)]}
