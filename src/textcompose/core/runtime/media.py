import mimetypes


def detect_media_kind(src: str, declared: str = "auto") -> str:
    if declared != "auto":
        return declared
    clean = src.split("?", 1)[0].split("#", 1)[0]
    mime, _ = mimetypes.guess_type(clean)
    if mime == "image/gif":
        return "animation"
    if mime is None:
        return "file"
    media_type = mime.partition("/")[0]
    if media_type == "image":
        return "photo"
    if media_type in ("video", "audio"):
        return media_type
    return "file"
