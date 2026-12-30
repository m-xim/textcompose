from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Final, Literal

from textcompose.core.errors import ComposeError
from textcompose.core.node import Block, Container, Content, Inline, Lazy, Node, Option
from textcompose.core.require import Require
from textcompose.core.runtime.frame import NONE_CONST, Fn

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


type MediaKind = Literal["auto", "photo", "video", "animation", "audio", "voice", "file"]


class Media(Node[Block]):
    """Single media block (`photo`, `video`, `animation`, `audio`, `voice`, `file`, or `auto` by extension)."""

    def __init__(
        self,
        src: Annotated[Lazy[str], Require(bool, raw=True)],
        *,
        kind: MediaKind = "auto",
        caption: Content[Inline] = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.src: Final = src
        self.kind: Final[MediaKind] = kind
        self.caption: Final = caption

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if required_slots is None:
            raise ComposeError("Media.compile requires evaluated required_slots")
        src_fn = compiler.transform(required_slots["src"], str)
        kind_fn = compiler.transform(src_fn, lambda src_str: compiler.fmt.detect_media_kind(src_str, self.kind))
        cap_fn = compiler.compile_child(self.caption, expected_kind=Inline) if self.caption is not None else NONE_CONST
        return compiler.compile_renders(self, {"src": src_fn, "kind": kind_fn, "caption": cap_fn})


@dataclass(frozen=True, slots=True)
class MediaAttrs(Option[Media]):
    """Optional media attribution and dimensions, interpreted by each target."""

    credit: Lazy[str | None] = None
    width: Lazy[int | None] = None
    height: Lazy[int | None] = None


class Gallery(Container[Block, Block]):
    """Media gallery (`layout='collage' | 'slideshow'`)."""

    _children_attr = "media"

    def __init__(
        self,
        *media: Annotated[Media, Require()],
        layout: Literal["collage", "slideshow"] = "collage",
        caption: Content[Inline] = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.media: Final = media
        self.layout: Final = layout
        self.caption: Final = caption
