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

pytest.importorskip("aiogram_dialog")

import textcompose as tc
from textcompose.integrations.aiogram_dialog import ComposeText


def test_dialog_text_uses_window_data_and_format():
    widget = ComposeText(_tc_Bold(tc.D.name), target=_tc_HTML)
    manager = Mock(middleware_data={})
    assert asyncio.run(widget.render_text({"name": "<Alice>"}, manager)) == "<b>&lt;Alice&gt;</b>"
    assert asyncio.run(widget.render_text({"name": "Bob"}, manager)) == "<b>Bob</b>"


def test_dialog_text_passes_translator_and_respects_when():
    translator = Mock()
    translator.get.return_value = "Hello Alice"
    widget = ComposeText(_tc_Tr("greeting", name=tc.D.name), when="visible")
    manager = Mock(middleware_data={})
    data = {"name": "Alice", "i18n": translator, "visible": True}
    assert asyncio.run(widget.render_text(data, manager)) == "Hello Alice"
    translator.get.assert_called_once_with("greeting", name="Alice")
    assert asyncio.run(widget.render_text({**data, "visible": False}, manager)) == ""


def test_constant_dialog_text_respects_visibility_and_custom_data_access():
    class Data(dict):
        def __init__(self):
            super().__init__(visible=True)
            self.lookups = []

        def get(self, key, default=None):
            self.lookups.append(key)
            return super().get(key, default)

    widget = ComposeText(_tc_Text("Hello"), when="visible")
    assert asyncio.run(widget.render_text({"visible": True}, Mock())) == "Hello"
    assert asyncio.run(widget.render_text({"visible": False}, Mock())) == ""
    data = Data()
    assert asyncio.run(widget.render_text(data, Mock(middleware_data={}))) == "Hello"
    assert data.lookups == ["visible", "i18n", "translator"]


def test_dialog_text_rejects_non_string_output():
    target: Any = _tc_TelegramRich
    widget = ComposeText(_tc_Paragraph("Hello"), target=target)
    with pytest.raises(TypeError, match="requires a format that renders a string"):
        asyncio.run(widget.render_text({}, Mock()))


def test_dialog_widgets_accept_precompiled_renderers_and_keep_visibility():
    greeting = _tc_Bold(tc.D.name)
    ready = tc.compile(greeting, target=_tc_HTML, cache=True)
    first = ComposeText(ready, when="first")
    second = ComposeText(greeting, target=_tc_HTML, when="second", cache=True)
    assert first.renderer is second.renderer is ready
    manager = Mock(middleware_data={})
    assert asyncio.run(first.render_text({"name": "<Ada>", "first": True}, manager)) == "<b>&lt;Ada&gt;</b>"
    assert asyncio.run(second.render_text({"name": "Bob", "first": True}, manager)) == ""
    with pytest.raises(TypeError, match="already defines its target and policy"):
        ComposeText(ready, target=_tc_HTML)


def test_dialog_text_passes_jinja_environment_from_middleware():
    pytest.importorskip("jinja2")
    from jinja2 import Environment

    from textcompose.integrations.jinja import Jinja

    env = Environment()
    env.filters["shout"] = str.upper
    widget = ComposeText(Jinja("{{ name | shout }}"))
    manager = Mock(middleware_data={})
    for key in ("jinja_env", "DialogsJinjaEnvironment"):
        manager.middleware_data = {key: env}
        assert asyncio.run(widget.render_text({"name": "Ada"}, manager)) == "ADA"


def test_dialog_text_uses_dispatcher_environment_and_ignores_bot():
    pytest.importorskip("jinja2")
    from aiogram import Dispatcher
    from aiogram_dialog.widgets.text import setup_jinja
    from jinja2 import Environment

    from textcompose.integrations.jinja import Jinja

    dispatcher = Dispatcher()
    setup_jinja(dispatcher, filters={"shout": str.upper})
    bot = Mock()
    bot.DialogsJinjaEnvironment = Environment(finalize=str.upper)
    manager = Mock(middleware_data={"bot": bot})
    simple = ComposeText(Jinja("{{ name }}"))
    assert asyncio.run(simple.render_text({"name": "Ada"}, manager)) == "Ada"

    manager.middleware_data["DialogsJinjaEnvironment"] = dispatcher["DialogsJinjaEnvironment"]
    widget = ComposeText(Jinja("{{ name | shout }}"))
    assert asyncio.run(widget.render_text({"name": "Ada"}, manager)) == "ADA"

    override = Environment()
    override.filters["shout"] = str.lower
    manager.middleware_data["jinja_env"] = override
    assert asyncio.run(widget.render_text({"name": "Ada"}, manager)) == "ada"
