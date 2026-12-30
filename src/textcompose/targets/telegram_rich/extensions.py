from dataclasses import dataclass

from aiogram.types import LoginUrl, SwitchInlineQueryChosenChat, WebAppInfo

from textcompose.core.node import Lazy, Option
from textcompose.nodes.blocks import Button, Media


@dataclass(frozen=True, slots=True)
class MediaOpts(Option[Media]):
    """Telegram-specific media settings attached with `Media(...).with_(MediaOpts(...))`."""

    spoiler: Lazy[bool] = False


@dataclass(frozen=True, slots=True)
class ButtonOpts(Option[Button]):
    """Telegram-specific button actions attached with `Button(...).with_(ButtonOpts(...))`."""

    callback_data: str | None = None
    copy_text: str | None = None
    switch_inline_query: str | None = None
    style: str | None = None
    web_app: WebAppInfo | None = None
    login_url: LoginUrl | None = None
    switch_inline_query_current_chat: str | None = None
    switch_inline_query_chosen_chat: SwitchInlineQueryChosenChat | None = None
    disabled: bool = False
