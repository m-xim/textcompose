from typing import Any

from aiogram.types import (
    InputMediaAnimation,
    InputMediaAudio,
    InputMediaDocument,
    InputMediaPhoto,
    InputMediaVideo,
    InputMediaVoiceNote,
    InputRichBlockAnimation,
    InputRichBlockAudio,
    InputRichBlockDocument,
    InputRichBlockPhoto,
    InputRichBlockUnion,
    InputRichBlockVideo,
    InputRichBlockVoiceNote,
    RichBlockCaption,
    RichTextUnion,
)

from textcompose.core.errors import ComposeError
from textcompose.targets.telegram_rich.extensions import MediaOpts


def render_media(
    src: str, media_kind: str, caption: RichTextUnion | None, opts: MediaOpts | None
) -> InputRichBlockUnion:
    credit = str(opts.credit) if opts and opts.credit is not None else None
    rich_caption = (
        RichBlockCaption(text=caption if caption is not None else "", credit=credit)
        if (caption is not None or credit is not None)
        else None
    )
    spoiler = bool(opts.spoiler) if opts else None
    width: Any = opts.width if opts else None
    height: Any = opts.height if opts else None
    match media_kind:
        case "photo":
            return InputRichBlockPhoto(
                photo=InputMediaPhoto(media=src, has_spoiler=spoiler, parse_mode=None), caption=rich_caption
            )
        case "video":
            return InputRichBlockVideo(
                video=InputMediaVideo(media=src, width=width, height=height, has_spoiler=spoiler, parse_mode=None),
                caption=rich_caption,
            )
        case "animation":
            return InputRichBlockAnimation(
                animation=InputMediaAnimation(
                    media=src, width=width, height=height, has_spoiler=spoiler, parse_mode=None
                ),
                caption=rich_caption,
            )
        case "audio":
            return InputRichBlockAudio(audio=InputMediaAudio(media=src, parse_mode=None), caption=rich_caption)
        case "voice":
            return InputRichBlockVoiceNote(
                voice_note=InputMediaVoiceNote(media=src, parse_mode=None), caption=rich_caption
            )
        case "file":
            return InputRichBlockDocument(document=InputMediaDocument(media=src, parse_mode=None), caption=rich_caption)
    raise ComposeError(f"Unknown Telegram rich media kind {media_kind!r}")
