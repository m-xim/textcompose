from typing import Any, cast

import pytest

from textcompose import Policy, render
from textcompose.integrations.aiogram import to_aiogram_rich_message
from textcompose.nodes import Media
from textcompose.targets.telegram_rich import RichBlock, TelegramRich
from textcompose.targets.telegram_rich.budget import count_rich_message_blocks, count_rich_message_chars


def test_media_caption_is_truncated_through_render() -> None:
    result = render(
        Media("file.jpg", caption="abcdefgh"), target=TelegramRich(policy=Policy(max_chars=3, limit_mode="truncate"))
    )
    block = result["blocks"][0]
    assert block["type"] == "photo"
    assert block["caption"]["text"] == "ab…"
    assert count_rich_message_chars(result) == 3


@pytest.mark.parametrize(
    "block",
    [
        RichBlock(type="mathematical_expression", expression="abcdefgh"),
        RichBlock(type="buttons", buttons=[{"text": "abcdefgh", "url": "https://example.com"}]),
        RichBlock(
            type="table",
            cells=[[{"text": "a", "align": "left", "valign": "top"}]],
            caption="abcdefgh",
        ),
        RichBlock(type="blockquote", blocks=[RichBlock(type="paragraph", text="a")], credit="abcdefgh"),
        RichBlock(
            type="paragraph",
            text={"type": "button", "button": {"text": "abcdefgh", "url": "https://example.com"}},
        ),
        RichBlock(
            type="photo",
            photo={"type": "photo", "media": "file.jpg"},
            caption={"text": "a", "credit": "abcdefgh"},
        ),
    ],
)
def test_truncation_covers_every_counted_field(block) -> None:
    target = TelegramRich()
    result = target.apply_limits({"blocks": [block]}, Policy(max_chars=3, limit_mode="truncate"))
    assert count_rich_message_chars(result) <= 3
    assert result["blocks"]
    to_aiogram_rich_message(result, validate=True)


@pytest.mark.parametrize("container_type", ["collage", "slideshow"])
def test_nested_media_container_obeys_both_limits(container_type: str) -> None:
    photo = RichBlock(
        type="photo",
        photo={"type": "photo", "media": "file.jpg"},
        caption={"text": "abcdefgh"},
    )
    block = RichBlock(type=container_type, blocks=[photo, photo], caption={"text": "caption"})
    result = TelegramRich().apply_limits({"blocks": [block]}, Policy(max_chars=3, max_blocks=2, limit_mode="truncate"))
    assert count_rich_message_blocks(result) <= 2
    assert count_rich_message_chars(result) <= 3
    outer = cast("dict[str, Any]", result["blocks"][0])
    assert outer["type"] == container_type
    inner = outer["blocks"][0]
    assert inner["type"] == "photo"
    assert inner["caption"]["text"] == "ab…"
    to_aiogram_rich_message(result, validate=True)
