from typing import TypedDict

from aiogram.types import InputRichMessage, MessageEntity

from textcompose.targets.telegram.types import TelegramTextMessageDict
from textcompose.targets.telegram_rich.types import InputRichMessageDict

__all__ = ["AiogramTextEntities", "to_aiogram_entities", "to_aiogram_rich_message"]


class AiogramTextEntities(TypedDict):
    text: str
    entities: list[MessageEntity]


def to_aiogram_entities(message: TelegramTextMessageDict, *, validate: bool = False) -> AiogramTextEntities:
    """Wrap or validate a `TelegramEntities` dict into `{"text": str, "entities": list[MessageEntity]}`.

    Can be unpacked directly into `await bot.send_message(chat_id, **to_aiogram_entities(payload))`
    or `await msg.answer(**to_aiogram_entities(payload))` without setting `parse_mode`.
    """
    raw_entities = message["entities"]
    if validate:
        entities = [MessageEntity.model_validate(item) for item in raw_entities]
    else:
        entities = [MessageEntity.model_construct(**item) for item in raw_entities]
    return {"text": message["text"], "entities": entities}


def to_aiogram_rich_message(message: InputRichMessageDict, *, validate: bool = False) -> InputRichMessage:
    """Wrap or validate a `TelegramRich` message dict into an `aiogram.types.InputRichMessage`.

    By default (`validate=False`), wraps `message` via `InputRichMessage.model_construct(**message)`
    with zero recursive Pydantic validation overhead while preserving full compatibility with
    `SendRichMessage`, `SendRichMessageDraft`, and `InputFile` multipart attachments.
    Pass `validate=True` to materialize nested `aiogram.types` models via `model_validate`.
    """
    if validate:
        return InputRichMessage.model_validate(message)
    return InputRichMessage.model_construct(**message)
