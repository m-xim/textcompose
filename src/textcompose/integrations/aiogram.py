from aiogram.types import InputRichMessage

from textcompose.targets.telegram_rich.types import InputRichMessageDict

__all__ = ["to_aiogram_rich_message"]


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
