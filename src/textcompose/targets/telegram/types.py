from typing import Any, Literal, NotRequired, TypedDict

type TelegramEntityType = Literal[
    "mention",
    "hashtag",
    "cashtag",
    "bot_command",
    "url",
    "email",
    "phone_number",
    "bank_card_number",
    "ton_address",
    "bold",
    "italic",
    "underline",
    "strikethrough",
    "spoiler",
    "blockquote",
    "expandable_blockquote",
    "code",
    "pre",
    "text_link",
    "text_mention",
    "custom_emoji",
    "date_time",
]


class MessageEntityDict(TypedDict):
    type: TelegramEntityType
    offset: int
    length: int
    url: NotRequired[str]
    user: NotRequired[dict[str, Any]]
    language: NotRequired[str]
    custom_emoji_id: NotRequired[str]
    unix_time: NotRequired[int]
    date_time_format: NotRequired[str]


class TelegramTextMessageDict(TypedDict):
    text: str
    entities: list[MessageEntityDict]
