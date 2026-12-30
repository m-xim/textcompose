"""Telegram renderers shared by both string formats."""

from typing import Any

from textcompose.core.registry import renders
from textcompose.nodes.blocks import Anchor, Button, Doc, Gallery, Paragraph
from textcompose.nodes.inline import Ref, Sub, Sup


@renders(Sub, Sup)
def render_sub_sup(self: Any, content: str | None) -> str | None:
    return content


@renders(Button)
def render_button(self: Any, text: str | None, url: str | None) -> str | None:
    return self.render_link(text, url) if url else text


@renders(Ref)
def render_ref(self: Any, content: str | None) -> str | None:
    return content


@renders(Doc)
def render_doc(self: Any, children: str | None) -> str:
    return children or ""


@renders(Paragraph)
def render_paragraph(self: Any, content: str | None) -> str | None:
    return content


@renders(Anchor)
def render_anchor(self: Any) -> None:
    return None


@renders(Gallery)
def render_gallery(self: Any, media: list[str], caption: str | None) -> str:
    joined = "\n".join(media)
    return f"{joined}\n{caption}" if caption else joined
