from typing import Any

from aiogram.types import (
    InputRichBlock,
    InputRichBlockBlockQuotation,
    InputRichBlockDetails,
    InputRichBlockExpandableBlockQuotation,
    InputRichBlockFooter,
    InputRichBlockParagraph,
    InputRichBlockPreformatted,
    InputRichBlockPullQuotation,
    InputRichBlockSectionHeading,
    InputRichBlockUnion,
    InputRichMessage,
    RichText,
    RichTextBold,
    RichTextCode,
    RichTextCustomEmoji,
    RichTextMathematicalExpression,
    RichTextUnion,
)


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
    """Convert evaluated `InputRichBlock`s into an inline `RichTextUnion` stream separated by `'\\n'`."""
    if value is None:
        return None
    if isinstance(value, (str, RichText)):
        return value
    if isinstance(value, list):
        if all(not isinstance(x, InputRichBlock) for x in value):
            return merge_adjacent_strings(value)
        pieces = [p for x in value if (p := flatten_rich_blocks_to_inline(x)) is not None]
        return merge_adjacent_strings(pieces, sep="\n")
    if isinstance(
        value,
        (
            InputRichBlockParagraph,
            InputRichBlockSectionHeading,
            InputRichBlockFooter,
            InputRichBlockPullQuotation,
        ),
    ):
        return value.text
    if isinstance(value, InputRichBlockPreformatted):
        return RichTextCode(text=value.text)
    if isinstance(value, (InputRichBlockBlockQuotation, InputRichBlockExpandableBlockQuotation)):
        return flatten_rich_blocks_to_inline(value.blocks)
    if isinstance(value, InputRichBlockDetails):
        body = flatten_rich_blocks_to_inline(value.blocks)
        return merge_adjacent_strings([RichTextBold(text=value.summary), body], sep="\n")
    return str(value)


def rich_text_to_plain(text: RichTextUnion) -> str:
    if isinstance(text, str):
        return text
    if isinstance(text, list):
        return "".join(rich_text_to_plain(part) for part in text)
    if isinstance(text, RichTextCustomEmoji):
        return text.alternative_text
    if isinstance(text, RichTextMathematicalExpression):
        return text.expression
    inner: RichTextUnion | None = getattr(text, "text", None)
    return rich_text_to_plain(inner) if inner is not None else ""


def join_rich_blocks(blocks: list[Any]) -> list[InputRichBlockUnion] | None:
    out: list[InputRichBlockUnion] = []
    for blk in blocks:
        if isinstance(blk, list):
            out.extend(item if isinstance(item, InputRichBlock) else InputRichBlockParagraph(text=item) for item in blk)
        elif isinstance(blk, InputRichBlock):
            out.append(blk)
        else:
            out.append(InputRichBlockParagraph(text=blk))
    return out or None


def pack_rich_root(value: Any) -> InputRichMessage:
    if value is None:
        return InputRichMessage(blocks=[])
    if isinstance(value, InputRichMessage):
        return value
    if isinstance(value, list):
        if value and all(isinstance(x, InputRichBlock) for x in value):
            return InputRichMessage(blocks=value)
        return InputRichMessage(blocks=[InputRichBlockParagraph(text=value)])
    if isinstance(value, InputRichBlock):
        return InputRichMessage(blocks=[value])
    return InputRichMessage(blocks=[InputRichBlockParagraph(text=value)])
