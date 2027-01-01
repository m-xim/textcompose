from typing import Any

from textcompose.core.errors import ComposeError
from textcompose.targets.telegram_rich.extensions import MediaOpts
from textcompose.targets.telegram_rich.types import RichBlock, RichBlockCaptionDict, RichTextUnion


def render_media(src: Any, media_kind: str, caption: RichTextUnion | None, opts: MediaOpts | None) -> RichBlock:
    credit = str(opts.credit) if opts and opts.credit is not None else None
    rich_caption: RichBlockCaptionDict | None = None
    if caption is not None or credit is not None:
        rich_caption = {"text": caption if caption is not None else ""}
        if credit is not None:
            rich_caption["credit"] = credit

    spoiler = bool(opts.spoiler) if opts else None
    width: Any = opts.width if opts else None
    height: Any = opts.height if opts else None

    match media_kind:
        case "photo":
            photo: dict[str, Any] = {"type": "photo", "media": src}
            if spoiler is not None:
                photo["has_spoiler"] = spoiler
            blk = RichBlock(type="photo", photo=photo)
        case "video":
            video: dict[str, Any] = {"type": "video", "media": src}
            if width is not None:
                video["width"] = width
            if height is not None:
                video["height"] = height
            if spoiler is not None:
                video["has_spoiler"] = spoiler
            blk = RichBlock(type="video", video=video)
        case "animation":
            animation: dict[str, Any] = {"type": "animation", "media": src}
            if width is not None:
                animation["width"] = width
            if height is not None:
                animation["height"] = height
            if spoiler is not None:
                animation["has_spoiler"] = spoiler
            blk = RichBlock(type="animation", animation=animation)
        case "audio":
            blk = RichBlock(type="audio", audio={"type": "audio", "media": src})
        case "voice":
            blk = RichBlock(type="voice_note", voice_note={"type": "voice_note", "media": src})
        case "file":
            blk = RichBlock(type="document", document={"type": "document", "media": src})
        case _:
            raise ComposeError(f"Unknown Telegram rich media kind {media_kind!r}")

    if rich_caption is not None:
        blk["caption"] = rich_caption
    return blk
