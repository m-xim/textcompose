import asyncio
from typing import Any
from unittest.mock import Mock

import pytest

from textcompose.nodes.blocks import Paragraph as _tc_Paragraph
from textcompose.nodes.inline import Bold as _tc_Bold
from textcompose.nodes.inline import Text as _tc_Text
from textcompose.nodes.inline import Tr as _tc_Tr
from textcompose.targets.telegram.html import TelegramHTML as _tc_HTML
from textcompose.targets.telegram_rich import TelegramRich as _tc_TelegramRich

pytest.importorskip("maxo")

from maxo.dialogs.widgets.kbd import Button
from maxo.dialogs.widgets.text import Multi

import textcompose as tc
from textcompose.integrations.maxo import ComposeText


def test_maxo_text_uses_window_data_and_format():
    widget = ComposeText(_tc_Bold(tc.D.name), target=_tc_HTML)
    manager = Mock()
    assert asyncio.run(widget.render_text({"name": "<Alice>"}, manager)) == "<b>&lt;Alice&gt;</b>"
    assert asyncio.run(widget.render_text({"name": "Bob"}, manager)) == "<b>Bob</b>"
    assert isinstance(Multi(widget).texts[0], ComposeText)
    assert Button(widget, id="profile")


def test_maxo_manager_context_filters_read_current_manager():
    manager = Mock()
    manager.dialog_data = {"name": "Ada"}
    manager.middleware_data = {"locale": "en"}
    widget = ComposeText(
        _tc_Text(tc.C.env.maxo.manager.dialog_data["name"], ":", tc.C.env.maxo.manager.middleware_data["locale"])
    )
    assert asyncio.run(widget.render_text({}, manager)) == "Ada:en"


def test_maxo_text_passes_translator_and_respects_when():
    translator = Mock()
    translator.get.return_value = "Hello Alice"
    widget = ComposeText(_tc_Tr("greeting", name=tc.D.name), when="visible")
    data = {"name": "Alice", "i18n": translator, "visible": True}
    assert asyncio.run(widget.render_text(data, Mock())) == "Hello Alice"
    translator.get.assert_called_once_with("greeting", name="Alice")
    assert asyncio.run(widget.render_text({**data, "visible": False}, Mock())) == ""


def test_maxo_text_rejects_non_string_output():
    target: Any = _tc_TelegramRich
    widget = ComposeText(_tc_Paragraph("Hello"), target=target)
    with pytest.raises(TypeError, match="requires a format that renders a string"):
        asyncio.run(widget.render_text({}, Mock()))


def test_maxo_text_accepts_compiled_renderer_and_cache():
    renderer = tc.compile(_tc_Bold(tc.D.name), target=_tc_HTML)
    widget = ComposeText(renderer)
    assert widget.renderer is renderer
    assert asyncio.run(widget.render_text({"name": "Ada"}, Mock())) == "<b>Ada</b>"

    with pytest.raises(TypeError, match="already defines its target and policy"):
        ComposeText(renderer, target=_tc_HTML)

    view = _tc_Paragraph("Static")
    cached_a = ComposeText(view, cache=True)
    cached_b = ComposeText(view, cache=True)
    assert cached_a.renderer is cached_b.renderer
    assert asyncio.run(cached_a.render_text({}, Mock())) == "Static"
