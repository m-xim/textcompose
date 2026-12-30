from dataclasses import dataclass

from aiogram.types import LoginUrl, SwitchInlineQueryChosenChat, WebAppInfo

from textcompose.core.node import Lazy, Option
from textcompose.nodes.blocks import Button, Media, Table


@dataclass(frozen=True, slots=True)
class MediaOpts(Option[Media]):
    """Telegram Rich media settings (`TelegramRich.media(...)`)."""

    spoiler: Lazy[bool] = False
    credit: Lazy[str | None] = None
    width: Lazy[int | None] = None
    height: Lazy[int | None] = None


@dataclass(frozen=True, slots=True)
class TableOpts(Option[Table]):
    """Telegram Rich table presentation settings (`TelegramRich.table(...)`)."""

    compact: bool = False
    striped: bool = False
    bordered: bool = False


@dataclass(frozen=True, slots=True)
class ButtonOpts(Option[Button]):
    """Telegram Rich button actions (`TelegramRich.button(...)`)."""

    callback_data: str | None = None
    copy_text: str | None = None
    switch_inline_query: str | None = None
    style: str | None = None
    web_app: WebAppInfo | None = None
    login_url: LoginUrl | None = None
    switch_inline_query_current_chat: str | None = None
    switch_inline_query_chosen_chat: SwitchInlineQueryChosenChat | None = None
    disabled: bool = False
