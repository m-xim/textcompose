import asyncio
from typing import Any
from unittest.mock import Mock

import pytest

pytest.importorskip("sulguk")
pytest.importorskip("aiogram_dialog")

from aiogram import Bot
from aiogram.methods import SendMessage
from sulguk import AiogramSulgukMiddleware, transform_html

from textcompose import D, compile, render
from textcompose.integrations.aiogram_dialog import ComposeText
from textcompose.integrations.sulguk import SulgukHTML
from textcompose.nodes import Bold, CodeBlock, Doc, Paragraph


def test_sulguk_target_preserves_line_breaks_and_utf16_entities() -> None:
    view = Doc(Paragraph("Hello ", Bold(D.name)), Paragraph("Second\nline"))
    renderer = compile(view, SulgukHTML)
    assert renderer.parse_mode == "sulguk"
    result = transform_html(renderer({"name": "😀"}))
    assert result.text == "Hello 😀\n\nSecond\nline"
    assert result.entities == [{"type": "bold", "offset": 6, "length": 2}]


def test_sulguk_preserves_preformatted_newlines() -> None:
    markup = render(CodeBlock("one\ntwo"), target=SulgukHTML)
    assert markup == "<pre>one\ntwo</pre>"
    assert "one\ntwo" in transform_html(markup).text


def test_dialog_widget_with_sulguk_middleware() -> None:
    widget = ComposeText(Paragraph("Hello ", Bold(D.name), "\nNext"), target=SulgukHTML)
    markup = asyncio.run(widget.render_text({"name": "Ada"}, Mock(middleware_data={})))
    method = SendMessage(chat_id=123, text=markup, parse_mode="sulguk")
    bot = Bot("123:TEST")
    middleware = AiogramSulgukMiddleware()

    async def send_without_network(bot, method) -> Any:
        return None

    asyncio.run(middleware(send_without_network, bot, method))
    assert method.text == "Hello Ada\nNext"
    assert method.parse_mode is None
    assert method.entities == [{"type": "bold", "offset": 6, "length": 3}]
