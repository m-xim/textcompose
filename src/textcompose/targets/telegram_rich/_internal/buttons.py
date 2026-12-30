from typing import Any

from aiogram.types import (
    CopyTextButton,
    DisabledButton,
    RichMessageButton,
    RichTextCustomEmoji,
    RichTextDateTime,
    RichTextUnion,
)

from textcompose.core.compiler import Compiler
from textcompose.core.errors import ComposeError
from textcompose.nodes.blocks import Button
from textcompose.targets.telegram_rich.extensions import ButtonOpts


def make_rich_button(
    text: RichTextUnion, url: str | None, node: Button, *, target: type[Any] | None = None
) -> RichMessageButton:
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
    return RichMessageButton(
        text=text,
        url=url,
        callback_data=options.callback_data if options else None,
        copy_text=CopyTextButton(text=options.copy_text) if options and options.copy_text is not None else None,
        switch_inline_query=options.switch_inline_query if options else None,
        style=options.style if options else None,
        web_app=options.web_app if options else None,
        login_url=options.login_url if options else None,
        switch_inline_query_current_chat=options.switch_inline_query_current_chat if options else None,
        switch_inline_query_chosen_chat=options.switch_inline_query_chosen_chat if options else None,
        disabled=DisabledButton() if options and options.disabled else None,
    )


def valid_button_text(text: RichTextUnion) -> bool:
    if isinstance(text, list):
        return all(valid_button_text(part) for part in text)
    return isinstance(text, (str, RichTextCustomEmoji, RichTextDateTime))
