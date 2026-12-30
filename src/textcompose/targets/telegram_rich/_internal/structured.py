from typing import Any

from textcompose.core.compiler import Compiler
from textcompose.core.registry import renders, resolves
from textcompose.core.runtime.frame import Fn, Frame
from textcompose.nodes.blocks import (
    Button,
    Buttons,
    Gallery,
    Map,
    Media,
    Table,
)
from textcompose.nodes.blocks._internal.table_types import RenderedCell
from textcompose.targets.telegram_rich._internal.buttons import make_rich_button
from textcompose.targets.telegram_rich._internal.media import render_media
from textcompose.targets.telegram_rich.extensions import MediaOpts, TableOpts
from textcompose.targets.telegram_rich.types import (
    InputRichBlockUnion,
    RichBlock,
    RichBlockTableCellDict,
    RichTextUnion,
)


class RichStructuredRenders:
    @renders(Table)
    def render_table(
        self,
        children: list[list[RenderedCell]],
        caption: RichTextUnion | None,
        opts: TableOpts | None = None,
    ) -> RichBlock:
        rich_rows: list[list[RichBlockTableCellDict]] = [
            [
                {
                    "text": c["text"],
                    "is_header": bool(c["header"]),
                    "align": c["align"] or "left",
                    "valign": c.get("valign") or "top",
                    "colspan": c["colspan"],
                    "rowspan": c["rowspan"],
                }
                for c in r
            ]
            for r in children
        ]
        blk = RichBlock(
            type="table",
            cells=rich_rows,
            is_compact=opts.compact if opts else False,
            is_striped=opts.striped if opts else False,
            is_bordered=opts.bordered if opts else False,
        )
        if caption is not None:
            blk["caption"] = caption
        return blk

    @resolves(MediaOpts)
    def resolve_media_options(self, opts: MediaOpts, compiler: Compiler) -> Fn:
        spoiler, credit, width, height = (
            compiler.compile_raw(value) for value in (opts.spoiler, opts.credit, opts.width, opts.height)
        )

        def resolved(frame: Frame) -> MediaOpts:
            return MediaOpts(spoiler(frame), credit(frame), width(frame), height(frame))

        return compiler.fold(resolved, spoiler, credit, width, height)

    @renders(Media)
    def render_media(
        self,
        src: Any,
        kind: str,
        caption: RichTextUnion | None,
        opts: MediaOpts | None = None,
    ) -> RichBlock:
        return render_media(src, kind, caption, opts)

    @renders(Gallery)
    def render_gallery(
        self,
        media: list[InputRichBlockUnion],
        layout: str,
        caption: RichTextUnion | None,
    ) -> RichBlock:
        gallery_type = "slideshow" if layout == "slideshow" else "collage"
        blk = RichBlock(type=gallery_type, blocks=media)
        if caption is not None:
            blk["caption"] = {"text": caption}
        return blk

    @renders(Map)
    def render_map(self, coords: tuple[float, float], zoom: int, caption: RichTextUnion | None) -> RichBlock:
        lat, lon = coords
        blk = RichBlock(type="map", location={"latitude": lat, "longitude": lon}, zoom=zoom)
        if caption is not None:
            blk["caption"] = {"text": caption}
        return blk

    @renders(Buttons)
    def render_buttons(
        self,
        buttons: list[tuple[RichTextUnion, str | None, Button]],
        align: str | None,
        per_row: int | None,
    ) -> list[RichBlock]:
        rich_btns = [make_rich_button(label, url, node, target=type(self)) for label, url, node in buttons]
        per_row = min(per_row, 8) if per_row is not None else 8
        out: list[RichBlock] = []
        for i in range(0, len(rich_btns), per_row):
            blk = RichBlock(type="buttons", buttons=rich_btns[i : i + per_row])
            if align is not None:
                blk["align"] = align
            out.append(blk)
        return out
