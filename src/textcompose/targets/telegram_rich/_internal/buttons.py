from typing import Any

from textcompose.core.compiler import Compiler
from textcompose.core.errors import ComposeError
from textcompose.nodes.blocks import Button
from textcompose.targets.telegram_rich.extensions import ButtonOpts
from textcompose.targets.telegram_rich.types import RichMessageButtonDict, RichTextUnion

_VALID_BUTTON_INLINE_TYPES = frozenset(("custom_emoji", "date_time"))


def make_rich_button(
    text: RichTextUnion, url: str | None, node: Button, *, target: type[Any] | None = None
) -> RichMessageButtonDict:
    options: ButtonOpts | None = Compiler.find_option(node, ButtonOpts, target=target)
    actions = (
        url,
        options.callback_data if options else None,
        options.copy_text if options else None,
        options.switch_inline_query if options else None,
        options.web_app if options else None,
        options.login_url if options else None,
        options.switch_inline_query_current_chat if options else None,
        options.switch_inline_query_chosen_chat if options else None,
        True if options and options.disabled else None,
    )
    if sum(action is not None for action in actions) != 1:
        raise ComposeError("A Telegram Rich button must have exactly one action")
    if options and options.style == "link" and options.callback_data is None:
        raise ComposeError("Telegram Rich button style 'link' requires a callback action")
    if not valid_button_text(text):
        raise ComposeError("Telegram Rich button text supports only plain text, custom emoji, and date-time")

    btn: RichMessageButtonDict = {"text": text}
    if url is not None:
        btn["url"] = url
    if options is not None:
        if options.callback_data is not None:
            btn["callback_data"] = options.callback_data
        if options.copy_text is not None:
            btn["copy_text"] = {"text": options.copy_text}
        if options.switch_inline_query is not None:
            btn["switch_inline_query"] = options.switch_inline_query
        if options.style is not None:
            btn["style"] = options.style
        if options.web_app is not None:
            btn["web_app"] = options.web_app
        if options.login_url is not None:
            btn["login_url"] = options.login_url
        if options.switch_inline_query_current_chat is not None:
            btn["switch_inline_query_current_chat"] = options.switch_inline_query_current_chat
        if options.switch_inline_query_chosen_chat is not None:
            btn["switch_inline_query_chosen_chat"] = options.switch_inline_query_chosen_chat
        if options.disabled:
            btn["disabled"] = {}
    return btn


def valid_button_text(text: RichTextUnion) -> bool:
    if isinstance(text, str):
        return True
    if isinstance(text, list):
        return all(valid_button_text(part) for part in text)
    if isinstance(text, dict):
        return text.get("type") in _VALID_BUTTON_INLINE_TYPES
    return False
