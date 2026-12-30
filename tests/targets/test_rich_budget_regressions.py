import pytest
from aiogram import types

from textcompose import Policy, render
from textcompose.nodes import Media
from textcompose.targets.telegram_rich import TelegramRich
from textcompose.targets.telegram_rich.budget import count_rich_message_blocks, count_rich_message_chars


def test_media_caption_is_truncated_through_render() -> None:
    result = render(
        Media("file.jpg", caption="abcdefgh"), target=TelegramRich(policy=Policy(max_chars=3, limit_mode="truncate"))
    )
    assert result.blocks is not None
    block = result.blocks[0]
    assert isinstance(block, types.InputRichBlockPhoto)
    assert isinstance(block.caption, types.RichBlockCaption)
    assert block.caption.text == "ab…"
    assert count_rich_message_chars(result) == 3


@pytest.mark.parametrize(
    "block",
    [
        types.InputRichBlockMathematicalExpression(expression="abcdefgh"),
        types.InputRichBlockButtons(buttons=[types.RichMessageButton(text="abcdefgh", url="https://example.com")]),
        types.InputRichBlockTable(
            cells=[[types.RichBlockTableCell(text="a", align="left", valign="top")]], caption="abcdefgh"
        ),
        types.InputRichBlockBlockQuotation(blocks=[types.InputRichBlockParagraph(text="a")], credit="abcdefgh"),
        types.InputRichBlockParagraph(
            text=types.RichTextButton(button=types.RichMessageButton(text="abcdefgh", url="https://example.com"))
        ),
        types.InputRichBlockPhoto(
            photo=types.InputMediaPhoto(media="file.jpg"), caption=types.RichBlockCaption(text="a", credit="abcdefgh")
        ),
    ],
)
def test_truncation_covers_every_counted_field(block) -> None:
    target = TelegramRich()
    result = target.apply_limits(types.InputRichMessage(blocks=[block]), Policy(max_chars=3, limit_mode="truncate"))
    assert count_rich_message_chars(result) <= 3
    assert result.blocks
    types.InputRichMessage.model_validate(result.model_dump())


@pytest.mark.parametrize("container", [types.InputRichBlockCollage, types.InputRichBlockSlideshow])
def test_nested_media_container_obeys_both_limits(container) -> None:
    photo = types.InputRichBlockPhoto(
        photo=types.InputMediaPhoto(media="file.jpg"), caption=types.RichBlockCaption(text="abcdefgh")
    )
    block = container(blocks=[photo, photo], caption=types.RichBlockCaption(text="caption"))
    result = TelegramRich().apply_limits(
        types.InputRichMessage(blocks=[block]), Policy(max_chars=3, max_blocks=2, limit_mode="truncate")
    )
    assert count_rich_message_blocks(result) <= 2
    assert count_rich_message_chars(result) <= 3
    assert result.blocks is not None
    outer = result.blocks[0]
    assert isinstance(outer, container)
    inner = outer.blocks[0]
    assert isinstance(inner, types.InputRichBlockPhoto)
    assert isinstance(inner.caption, types.RichBlockCaption)
    assert inner.caption.text == "ab…"
    types.InputRichMessage.model_validate(result.model_dump())
