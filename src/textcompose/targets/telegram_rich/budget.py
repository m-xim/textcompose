from typing import Any, cast

from textcompose.core.errors import LimitError
from textcompose.core.policy import LimitCheck
from textcompose.targets.telegram_rich.types import (
    InputRichBlockUnion,
    InputRichMessageDict,
    RichBlock,
    RichTextUnion,
)

_TEXT_BLOCK_TYPES = frozenset(("paragraph", "heading", "footer", "pullquote", "pre", "thinking"))
_QUOTE_BLOCK_TYPES = frozenset(("blockquote", "expandable_blockquote"))
_GALLERY_BLOCK_TYPES = frozenset(("collage", "slideshow"))
_MEDIA_BLOCK_TYPES = frozenset(("animation", "audio", "document", "map", "photo", "video", "voice_note"))
_CONTAINER_BLOCK_TYPES = frozenset(("details", "blockquote", "expandable_blockquote", "collage", "slideshow"))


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
    if isinstance(rt, dict):
        node: Any = rt
        rtype = node.get("type")
        if rtype == "mathematical_expression":
            cut_str, u = truncate_rich_text(str(node.get("expression", "")), budget)
            return ({"type": "mathematical_expression", "expression": str(cut_str)}, u) if cut_str else (None, 0)
        if rtype == "custom_emoji":
            cut, used = truncate_rich_text(str(node.get("alternative_text", "")), budget)
            if cut is None:
                return None, 0
            return cast("RichTextUnion", {**node, "alternative_text": str(cut)}), used
        if rtype == "button":
            btn = node["button"]
            cut, used = truncate_rich_text(btn["text"], budget)
            if cut is None:
                return None, 0
            return cast("RichTextUnion", {"type": "button", "button": {**btn, "text": cut}}), used
        inner: Any = node.get("text")
        if inner is None:
            return rt, 0
        cut, used = truncate_rich_text(inner, budget)
        if cut is None:
            return None, 0
        return (rt if cut == inner else cast("RichTextUnion", {**node, "text": cut})), used
    return None, 0


def _copy_block(blk: Any, **updates: Any) -> RichBlock:
    out = RichBlock(blk)
    for k, v in updates.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    return out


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

    def cut_caption(caption: Any) -> dict[str, Any] | None:
        if caption is None:
            return None
        text = cut_text(caption.get("text"))
        if text is None:
            return None
        out: dict[str, Any] = {"text": text}
        credit = cut_text(caption.get("credit"))
        if credit is not None:
            out["credit"] = credit
        return out

    def walk_list(blks: list[Any]) -> list[InputRichBlockUnion]:
        nonlocal rem_blocks, rem_chars
        out: list[InputRichBlockUnion] = []
        for blk in blks:
            if rem_blocks <= 0 or rem_chars <= 0:
                break
            rem_blocks -= 1
            btype = blk.get("type")

            if btype in _TEXT_BLOCK_TYPES:
                txt = blk["text"]
                cut, used = truncate_rich_text(txt, rem_chars)
                rem_chars -= used
                if cut is not None:
                    out.append(blk if cut == txt else _copy_block(blk, text=cut))
            elif btype == "details":
                sum_cut, used = truncate_rich_text(blk["summary"], rem_chars)
                rem_chars -= used
                inner_blks = walk_list(blk["blocks"])
                if sum_cut is not None and inner_blks:
                    out.append(_copy_block(blk, summary=sum_cut, blocks=inner_blks))
            elif btype in _QUOTE_BLOCK_TYPES:
                inner_blks = walk_list(blk["blocks"])
                if inner_blks:
                    out.append(_copy_block(blk, blocks=inner_blks, credit=cut_text(blk.get("credit"))))
            elif btype == "list":
                new_items: list[dict[str, Any]] = []
                for it in blk["items"]:
                    if rem_blocks <= 0 or rem_chars <= 0:
                        break
                    sub = walk_list(it["blocks"])
                    if sub:
                        new_items.append({**it, "blocks": sub})
                if new_items:
                    out.append(_copy_block(blk, items=new_items))
            elif btype == "table":
                new_rows: list[list[dict[str, Any]]] = []
                for r in blk["cells"]:
                    if rem_chars <= 0:
                        break
                    new_r: list[dict[str, Any]] = []
                    for c in r:
                        ctext = c.get("text")
                        if ctext is None:
                            new_r.append(c)
                        else:
                            cut_c, u = truncate_rich_text(ctext, rem_chars)
                            rem_chars -= u
                            cell_copy = dict(c)
                            if cut_c is None:
                                cell_copy.pop("text", None)
                            else:
                                cell_copy["text"] = cut_c
                            new_r.append(cell_copy)
                    new_rows.append(new_r)
                out.append(_copy_block(blk, cells=new_rows, caption=cut_text(blk.get("caption"))))
            elif btype == "mathematical_expression":
                expression = cut_text(blk["expression"])
                if expression is not None:
                    out.append(_copy_block(blk, expression=expression))
            elif btype == "buttons":
                buttons = []
                for button in blk["buttons"]:
                    text = cut_text(button["text"])
                    if text is None:
                        break
                    buttons.append({**button, "text": text})
                if buttons:
                    out.append(_copy_block(blk, buttons=buttons))
            elif btype in _GALLERY_BLOCK_TYPES:
                children = walk_list(blk["blocks"])
                if children:
                    out.append(_copy_block(blk, caption=cut_caption(blk.get("caption")), blocks=children))
            elif btype in _MEDIA_BLOCK_TYPES:
                out.append(_copy_block(blk, caption=cut_caption(blk.get("caption"))))
            else:
                out.append(blk)
        return out

    return walk_list(blocks)


def count_rich_text_chars(rt: Any) -> int:
    if rt is None:
        return 0
    rt_type = type(rt)
    if rt_type is str:
        return len(rt)
    if rt_type is list:
        total = 0
        for part in rt:
            total += count_rich_text_chars(part)
        return total
    if isinstance(rt, dict):
        rtype = rt.get("type")
        if rtype == "mathematical_expression":
            return len(rt.get("expression", ""))
        if rtype == "custom_emoji":
            return len(rt.get("alternative_text", ""))
        if rtype == "button":
            return count_rich_text_chars(rt["button"]["text"])
        return count_rich_text_chars(rt.get("text"))
    return 0


def count_rich_block_chars(blk: Any) -> int:
    btype = blk.get("type")
    if btype in _TEXT_BLOCK_TYPES:
        return count_rich_text_chars(blk.get("text"))
    if btype == "mathematical_expression":
        return len(blk.get("expression", ""))
    if btype == "details":
        total = count_rich_text_chars(blk.get("summary"))
        for child in blk.get("blocks", ()):
            total += count_rich_block_chars(child)
        return total
    if btype in _QUOTE_BLOCK_TYPES:
        total = count_rich_text_chars(blk.get("credit"))
        for child in blk.get("blocks", ()):
            total += count_rich_block_chars(child)
        return total
    if btype == "list":
        total = 0
        for item in blk.get("items", ()):
            for child in item.get("blocks", ()):
                total += count_rich_block_chars(child)
        return total
    if btype == "table":
        total = count_rich_text_chars(blk.get("caption"))
        for row in blk.get("cells", ()):
            for cell in row:
                total += count_rich_text_chars(cell.get("text"))
        return total
    if btype == "buttons":
        total = 0
        for button in blk.get("buttons", ()):
            total += count_rich_text_chars(button.get("text"))
        return total
    if btype in _GALLERY_BLOCK_TYPES:
        caption = blk.get("caption")
        total = (
            count_rich_text_chars(caption.get("text")) + count_rich_text_chars(caption.get("credit")) if caption else 0
        )
        for child in blk.get("blocks", ()):
            total += count_rich_block_chars(child)
        return total
    if btype in _MEDIA_BLOCK_TYPES:
        caption = blk.get("caption")
        return (
            count_rich_text_chars(caption.get("text")) + count_rich_text_chars(caption.get("credit")) if caption else 0
        )
    return 0


def count_rich_message_chars(msg: InputRichMessageDict) -> int:
    """Count total visible characters across all blocks in an `InputRichMessageDict`."""
    blocks = msg.get("blocks")
    if not blocks:
        return 0
    total = 0
    for blk in blocks:
        total += count_rich_block_chars(blk)
    return total


def count_rich_message_blocks(msg: InputRichMessageDict) -> int:
    """Count blocks recursively, including blocks in containers and list items."""
    blocks = msg.get("blocks")
    if not blocks:
        return 0

    def count(blk: Any) -> int:
        btype = blk.get("type")
        if btype in _CONTAINER_BLOCK_TYPES:
            total = 1
            for child in blk.get("blocks", ()):
                total += count(child)
            return total
        if btype == "list":
            total = 1
            for item in blk.get("items", ()):
                for child in item.get("blocks", ()):
                    total += count(child)
            return total
        return 1

    total = 0
    for blk in blocks:
        total += count(blk)
    return total


def make_max_length_limit(max_length: int, name: str = "max_length") -> LimitCheck:
    """Create a post-render check enforcing a maximum character length on `InputRichMessageDict`."""

    def check(result: object) -> None:
        if isinstance(result, dict) and "blocks" in result:
            actual = count_rich_message_chars(cast("InputRichMessageDict", result))
            if actual > max_length:
                raise LimitError(name, actual, max_length)

    return check
