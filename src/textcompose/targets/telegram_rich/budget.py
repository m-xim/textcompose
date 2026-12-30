from aiogram.types import (
    InputRichBlockAnimation,
    InputRichBlockAudio,
    InputRichBlockBlockQuotation,
    InputRichBlockButtons,
    InputRichBlockCollage,
    InputRichBlockDetails,
    InputRichBlockDocument,
    InputRichBlockExpandableBlockQuotation,
    InputRichBlockFooter,
    InputRichBlockList,
    InputRichBlockListItem,
    InputRichBlockMap,
    InputRichBlockMathematicalExpression,
    InputRichBlockParagraph,
    InputRichBlockPhoto,
    InputRichBlockPreformatted,
    InputRichBlockPullQuotation,
    InputRichBlockSectionHeading,
    InputRichBlockSlideshow,
    InputRichBlockTable,
    InputRichBlockThinking,
    InputRichBlockUnion,
    InputRichBlockVideo,
    InputRichBlockVoiceNote,
    InputRichMessage,
    RichBlockTableCell,
    RichTextButton,
    RichTextCustomEmoji,
    RichTextMathematicalExpression,
    RichTextUnion,
)

from textcompose.core.errors import LimitError
from textcompose.core.policy import LimitCheck


def truncate_rich_text(rt: RichTextUnion, budget: int) -> tuple[RichTextUnion | None, int]:
    """Truncate `RichTextUnion` tree to at most `budget` characters. Returns `(truncated_rt, used_chars)`."""
    if budget <= 0:
        return None, 0
    if isinstance(rt, str):
        if len(rt) <= budget:
            return rt, len(rt)
        if budget == 1:
            return "…", 1
        return rt[: budget - 1] + "…", budget
    if isinstance(rt, list):
        acc: list[RichTextUnion] = []
        used = 0
        for part in rt:
            rem = budget - used
            if rem <= 0:
                break
            cut, part_used = truncate_rich_text(part, rem)
            if cut is not None:
                acc.append(cut)
                used += part_used
        if not acc:
            return None, 0
        return (acc[0] if len(acc) == 1 else acc), used
    if isinstance(rt, RichTextMathematicalExpression):
        cut_str, u = truncate_rich_text(rt.expression, budget)
        return (RichTextMathematicalExpression(expression=str(cut_str)), u) if cut_str else (None, 0)
    if isinstance(rt, RichTextCustomEmoji):
        cut, used = truncate_rich_text(rt.alternative_text, budget)
        return (rt.model_copy(update={"alternative_text": cut}), used) if cut is not None else (None, 0)
    if isinstance(rt, RichTextButton):
        cut, used = truncate_rich_text(rt.button.text, budget)
        if cut is None:
            return None, 0
        return rt.model_copy(update={"button": rt.button.model_copy(update={"text": cut})}), used
    inner: RichTextUnion | None = getattr(rt, "text", None)
    if inner is None:
        return rt, 0
    cut, used = truncate_rich_text(inner, budget)
    if cut is None:
        return None, 0
    return rt if cut == inner else rt.model_copy(update={"text": cut}), used


def enforce_rich_budget(
    blocks: list[InputRichBlockUnion],
    *,
    max_blocks: int,
    max_chars: int,
) -> list[InputRichBlockUnion]:
    """Recursively enforce `max_blocks` and `max_chars` across nested `InputRichBlockUnion` containers."""
    rem_blocks = max_blocks if max_blocks > 0 else 10**9
    rem_chars = max_chars if max_chars > 0 else 10**9

    def cut_text(value: RichTextUnion | None) -> RichTextUnion | None:
        nonlocal rem_chars
        if value is None:
            return None
        cut, used = truncate_rich_text(value, rem_chars)
        rem_chars -= used
        return cut

    def cut_caption(caption):
        if caption is None:
            return None
        text = cut_text(caption.text)
        if text is None:
            return None
        return caption.model_copy(update={"text": text, "credit": cut_text(caption.credit)})

    def walk_list(blks: list[InputRichBlockUnion]) -> list[InputRichBlockUnion]:
        nonlocal rem_blocks, rem_chars
        out: list[InputRichBlockUnion] = []
        for blk in blks:
            if rem_blocks <= 0 or rem_chars <= 0:
                break
            rem_blocks -= 1

            if isinstance(
                blk,
                (
                    InputRichBlockParagraph,
                    InputRichBlockSectionHeading,
                    InputRichBlockFooter,
                    InputRichBlockPullQuotation,
                    InputRichBlockPreformatted,
                    InputRichBlockThinking,
                ),
            ):
                cut, used = truncate_rich_text(blk.text, rem_chars)
                rem_chars -= used
                if cut is not None:
                    out.append(blk if cut == blk.text else blk.model_copy(update={"text": cut}))
            elif isinstance(blk, InputRichBlockDetails):
                sum_cut, used = truncate_rich_text(blk.summary, rem_chars)
                rem_chars -= used
                inner_blks = walk_list(blk.blocks)
                if sum_cut is not None and inner_blks:
                    out.append(blk.model_copy(update={"summary": sum_cut, "blocks": inner_blks}))
            elif isinstance(blk, (InputRichBlockBlockQuotation, InputRichBlockExpandableBlockQuotation)):
                inner_blks = walk_list(blk.blocks)
                if inner_blks:
                    out.append(blk.model_copy(update={"blocks": inner_blks, "credit": cut_text(blk.credit)}))
            elif isinstance(blk, InputRichBlockList):
                new_items: list[InputRichBlockListItem] = []
                for it in blk.items:
                    if rem_blocks <= 0 or rem_chars <= 0:
                        break
                    sub = walk_list(it.blocks)
                    if sub:
                        new_items.append(it.model_copy(update={"blocks": sub}))
                if new_items:
                    out.append(blk.model_copy(update={"items": new_items}))
            elif isinstance(blk, InputRichBlockTable):
                new_rows: list[list[RichBlockTableCell]] = []
                for r in blk.cells:
                    if rem_chars <= 0:
                        break
                    new_r: list[RichBlockTableCell] = []
                    for c in r:
                        if c.text is None:
                            new_r.append(c)
                        else:
                            cut_c, u = truncate_rich_text(c.text, rem_chars)
                            rem_chars -= u
                            new_r.append(c.model_copy(update={"text": cut_c}))
                    new_rows.append(new_r)
                out.append(blk.model_copy(update={"cells": new_rows, "caption": cut_text(blk.caption)}))
            elif isinstance(blk, InputRichBlockMathematicalExpression):
                expression = cut_text(blk.expression)
                if expression is not None:
                    out.append(blk.model_copy(update={"expression": expression}))
            elif isinstance(blk, InputRichBlockButtons):
                buttons = []
                for button in blk.buttons:
                    text = cut_text(button.text)
                    if text is None:
                        break
                    buttons.append(button.model_copy(update={"text": text}))
                if buttons:
                    out.append(blk.model_copy(update={"buttons": buttons}))
            elif isinstance(blk, (InputRichBlockCollage, InputRichBlockSlideshow)):
                children = walk_list(blk.blocks)
                if children:
                    out.append(blk.model_copy(update={"caption": cut_caption(blk.caption), "blocks": children}))
            elif isinstance(
                blk,
                (
                    InputRichBlockAnimation,
                    InputRichBlockAudio,
                    InputRichBlockDocument,
                    InputRichBlockMap,
                    InputRichBlockPhoto,
                    InputRichBlockVideo,
                    InputRichBlockVoiceNote,
                ),
            ):
                out.append(blk.model_copy(update={"caption": cut_caption(blk.caption)}))
            else:
                out.append(blk)
        return out

    return walk_list(blocks)


def count_rich_text_chars(rt: RichTextUnion | None) -> int:
    if rt is None:
        return 0
    if isinstance(rt, str):
        return len(rt)
    if isinstance(rt, list):
        return sum(count_rich_text_chars(part) for part in rt)
    if isinstance(rt, RichTextMathematicalExpression):
        return len(rt.expression)
    if isinstance(rt, RichTextCustomEmoji):
        return len(rt.alternative_text)
    if isinstance(rt, RichTextButton):
        return count_rich_text_chars(rt.button.text)
    inner = getattr(rt, "text", None)
    return count_rich_text_chars(inner)


def count_rich_block_chars(blk: InputRichBlockUnion) -> int:
    if isinstance(
        blk,
        (
            InputRichBlockParagraph,
            InputRichBlockSectionHeading,
            InputRichBlockFooter,
            InputRichBlockPullQuotation,
        ),
    ):
        return count_rich_text_chars(blk.text)
    if isinstance(blk, InputRichBlockPreformatted):
        return count_rich_text_chars(blk.text)
    if isinstance(blk, InputRichBlockMathematicalExpression):
        return len(blk.expression)
    if isinstance(blk, InputRichBlockDetails):
        return count_rich_text_chars(blk.summary) + sum(count_rich_block_chars(b) for b in blk.blocks)
    if isinstance(blk, (InputRichBlockBlockQuotation, InputRichBlockExpandableBlockQuotation)):
        return sum(count_rich_block_chars(b) for b in blk.blocks) + count_rich_text_chars(blk.credit)
    if isinstance(blk, InputRichBlockList):
        return sum(sum(count_rich_block_chars(b) for b in it.blocks) for it in blk.items)
    if isinstance(blk, InputRichBlockTable):
        cells = sum(count_rich_text_chars(c.text) for row in blk.cells for c in row)
        return cells + count_rich_text_chars(blk.caption)
    if isinstance(blk, InputRichBlockButtons):
        return sum(count_rich_text_chars(button.text) for button in blk.buttons)
    if isinstance(blk, (InputRichBlockCollage, InputRichBlockSlideshow)):
        caption = blk.caption
        caption_chars = count_rich_text_chars(caption.text) + count_rich_text_chars(caption.credit) if caption else 0
        return caption_chars + sum(count_rich_block_chars(child) for child in blk.blocks)
    if isinstance(
        blk,
        (
            InputRichBlockAnimation,
            InputRichBlockAudio,
            InputRichBlockDocument,
            InputRichBlockMap,
            InputRichBlockPhoto,
            InputRichBlockVideo,
            InputRichBlockVoiceNote,
        ),
    ):
        caption = blk.caption
        return count_rich_text_chars(caption.text) + count_rich_text_chars(caption.credit) if caption else 0
    if isinstance(blk, InputRichBlockThinking):
        return count_rich_text_chars(blk.text)
    return 0


def count_rich_message_chars(msg: InputRichMessage) -> int:
    """Count total visible characters across all blocks in an `InputRichMessage`."""
    return sum(count_rich_block_chars(b) for b in msg.blocks or ())


def count_rich_message_blocks(msg: InputRichMessage) -> int:
    """Count blocks recursively, including blocks in containers and list items."""

    def count(blk: InputRichBlockUnion) -> int:
        if isinstance(
            blk, (InputRichBlockDetails, InputRichBlockBlockQuotation, InputRichBlockExpandableBlockQuotation)
        ):
            return 1 + sum(count(child) for child in blk.blocks)
        if isinstance(blk, InputRichBlockList):
            return 1 + sum(count(child) for item in blk.items for child in item.blocks)
        if isinstance(blk, (InputRichBlockCollage, InputRichBlockSlideshow)):
            return 1 + sum(count(child) for child in blk.blocks)
        return 1

    return sum(count(blk) for blk in msg.blocks or ())


def make_max_length_limit(max_length: int, name: str = "max_length") -> LimitCheck:
    """Create a post-render check enforcing a maximum character length on `InputRichMessage`."""

    def check(result: object) -> None:
        if isinstance(result, InputRichMessage):
            actual = count_rich_message_chars(result)
            if actual > max_length:
                raise LimitError(name, actual, max_length)

    return check
