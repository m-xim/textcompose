from aiogram.types import (
    InputRichBlockButtons,
    InputRichBlockCollage,
    InputRichBlockMap,
    InputRichBlockSlideshow,
    InputRichBlockTable,
    InputRichBlockUnion,
    Location,
    RichBlockCaption,
    RichBlockTableCell,
    RichTextUnion,
)

from textcompose.core.compiler import Compiler
from textcompose.core.registry import renders, resolves
from textcompose.core.runtime.frame import Fn, Frame
from textcompose.nodes.blocks import (
    Button,
    Buttons,
    Gallery,
    Map,
    Media,
    MediaAttrs,
    Table,
    TableStyle,
)
from textcompose.nodes.blocks._internal.table_types import RenderedCell
from textcompose.targets.telegram_rich._internal.buttons import make_rich_button
from textcompose.targets.telegram_rich._internal.media import render_media
from textcompose.targets.telegram_rich.extensions import (
    MediaOpts,
)


class RichStructuredRenders:
    @renders(Table)
    def render_table(
        self,
        children: list[list[RenderedCell]],
        caption: RichTextUnion | None,
        opts: TableStyle | None = None,
    ) -> InputRichBlockTable:
        rich_rows = [
            [
                RichBlockTableCell(
                    text=c["text"],
                    is_header=bool(c["header"]),
                    align=c["align"] or "left",
                    valign=c.get("valign") or "top",
                    colspan=c["colspan"],
                    rowspan=c["rowspan"],
                )
                for c in r
            ]
            for r in children
        ]
        return InputRichBlockTable(
            cells=rich_rows,
            caption=caption,
            is_compact=opts.compact if opts else False,
            is_striped=opts.striped if opts else False,
            is_bordered=opts.bordered if opts else False,
        )

    @resolves(MediaOpts)
    def resolve_media_options(self, opts: MediaOpts, compiler: Compiler) -> Fn:
        spoiler = compiler.compile_raw(opts.spoiler)

        def resolved(frame: Frame) -> MediaOpts:
            return MediaOpts(spoiler(frame))

        return compiler.fold(resolved, spoiler)

    @resolves(MediaAttrs)
    def resolve_media_attrs(self, attrs: MediaAttrs, compiler: Compiler) -> Fn:
        credit, width, height = (compiler.compile_raw(value) for value in (attrs.credit, attrs.width, attrs.height))

        def resolved(frame: Frame) -> MediaAttrs:
            return MediaAttrs(credit(frame), width(frame), height(frame))

        return compiler.fold(resolved, credit, width, height)

    @renders(Media)
    def render_media(
        self,
        src: str,
        kind: str,
        caption: RichTextUnion | None,
        opts: MediaOpts | None = None,
        attrs: MediaAttrs | None = None,
    ) -> InputRichBlockUnion:
        return render_media(src, kind, caption, opts, attrs)

    @renders(Gallery)
    def render_gallery(
        self,
        media: list[InputRichBlockUnion],
        layout: str,
        caption: RichTextUnion | None,
    ) -> InputRichBlockCollage | InputRichBlockSlideshow:
        gallery_type = InputRichBlockSlideshow if layout == "slideshow" else InputRichBlockCollage
        rich_caption = RichBlockCaption(text=caption) if caption is not None else None
        return gallery_type(blocks=media, caption=rich_caption)

    @renders(Map)
    def render_map(self, coords: tuple[float, float], zoom: int, caption: RichTextUnion | None) -> InputRichBlockMap:
        lat, lon = coords
        rich_caption = RichBlockCaption(text=caption) if caption is not None else None
        return InputRichBlockMap(location=Location(latitude=lat, longitude=lon), zoom=zoom, caption=rich_caption)

    @renders(Buttons)
    def render_buttons(
        self,
        buttons: list[tuple[RichTextUnion, str | None, Button]],
        align: str | None,
        per_row: int | None,
    ) -> list[InputRichBlockButtons]:
        rich_btns = [make_rich_button(label, url, node) for label, url, node in buttons]
        per_row = min(per_row, 8) if per_row is not None else 8
        return [
            InputRichBlockButtons(buttons=rich_btns[i : i + per_row], align=align)
            for i in range(0, len(rich_btns), per_row)
        ]
