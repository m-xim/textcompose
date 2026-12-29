from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from textcompose.core.runtime.frame import normalize_empty


@dataclass(slots=True)
class DividerMark:
    render: Callable[[], Any]


@dataclass(slots=True)
class FooterMark:
    content: Any
    divider: DividerMark


def normalize_block_stream(blocks: list[Any]) -> list[Any]:
    if not blocks:
        return []

    # Fast path: most streams have no divider/footer marks, so avoid allocating `expanded`.
    for block in blocks:
        if isinstance(block, (DividerMark, FooterMark)):
            break
    else:
        return blocks.copy()

    expanded: list[Any] = []
    for blk in blocks:
        if isinstance(blk, FooterMark):
            expanded.append(blk.divider)
            expanded.append(blk.content)
        else:
            expanded.append(blk)

    start = 0
    while start < len(expanded) and isinstance(expanded[start], DividerMark):
        start += 1

    end = len(expanded)
    while end > start and isinstance(expanded[end - 1], DividerMark):
        end -= 1

    if start >= end:
        return []

    result: list[Any] = []
    prev_was_divider = False
    for item in expanded[start:end]:
        if isinstance(item, DividerMark):
            if prev_was_divider:
                continue
            prev_was_divider = True
            rendered_div = normalize_empty(item.render())
            if rendered_div is not None:
                result.append(rendered_div)
        else:
            prev_was_divider = False
            result.append(item)

    return result
