from typing import Any, cast

import pytest

pytest.importorskip("aiogram")

from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.methods import SendRichMessage
from aiogram.types import BufferedInputFile, InputRichBlockParagraph, InputRichMessage, RichTextBold

import textcompose as tc
from textcompose import nodes as n
from textcompose.integrations.aiogram import to_aiogram_rich_message
from textcompose.targets.telegram_rich import TelegramRich


def test_to_aiogram_rich_message_fast_and_validated_produce_identical_wire_payload() -> None:
    file = BufferedInputFile(b"img", filename="pic.jpg")
    view = n.Doc(
        n.Heading("Title", level=2),
        n.Paragraph(n.Bold("Hello, "), tc.D.name),
        n.Media("placeholder.jpg", kind="photo", caption="Attachment"),
    )
    payload = tc.render(view, {"name": "Ada"}, target=TelegramRich(is_rtl=True))
    media_block = cast("dict[str, Any]", payload["blocks"][2])
    cast("dict[str, Any]", media_block["photo"])["media"] = file

    fast = to_aiogram_rich_message(payload)
    validated = to_aiogram_rich_message(payload, validate=True)

    assert isinstance(fast, InputRichMessage)
    assert isinstance(validated, InputRichMessage)
    assert validated.is_rtl is True
    assert validated.blocks is not None
    assert validated.blocks[1] == InputRichBlockParagraph(text=[RichTextBold(text="Hello, "), "Ada"])

    session = AiohttpSession()
    bot = Bot("42:TESTTOKEN")
    files_fast: dict = {}
    files_val: dict = {}
    wire_fast = session.prepare_value(
        SendRichMessage(chat_id=1, rich_message=fast).model_dump(warnings=False),
        bot=bot,
        files=files_fast,
        _dumps_json=False,
    )
    wire_val = session.prepare_value(
        SendRichMessage(chat_id=1, rich_message=validated).model_dump(warnings=False),
        bot=bot,
        files=files_val,
        _dumps_json=False,
    )

    assert list(files_fast.values()) == [file]
    assert list(files_val.values()) == [file]
    assert wire_fast["chat_id"] == wire_val["chat_id"] == 1
    assert wire_fast["rich_message"]["is_rtl"] is True
    assert wire_fast["rich_message"]["blocks"][:2] == wire_val["rich_message"]["blocks"][:2]
