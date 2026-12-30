from typing import Any

from textcompose.core.registry import renders
from textcompose.nodes.blocks import (
    Anchor,
    CodeBlock,
    Doc,
    Footer,
    Heading,
    List,
    Paragraph,
    PullQuote,
    Quote,
    Section,
    Thinking,
)
from textcompose.targets.telegram_rich.types import (
    InputRichBlockListItemDict,
    InputRichBlockUnion,
    RichBlock,
    RichTextUnion,
)


class RichBlockRenders:
    @renders(Doc)
    def render_doc(self, children: list[InputRichBlockUnion] | None) -> list[InputRichBlockUnion]:
        return children or []

    @renders(Thinking)
    def render_thinking(self, content: RichTextUnion) -> RichBlock:
        return RichBlock(type="thinking", text=content)

    @renders(Paragraph)
    def render_paragraph(self, content: RichTextUnion) -> RichBlock | None:
        return RichBlock(type="paragraph", text=content)

    @renders(Footer)
    def render_footer(self, content: RichTextUnion) -> RichBlock | None:
        return RichBlock(type="footer", text=content)

    @renders(Heading)
    def render_heading(self, content: RichTextUnion, level: int) -> RichBlock | None:
        return RichBlock(type="heading", text=content, size=max(1, min(6, level)))

    @renders(Anchor)
    def render_anchor(self, name: str) -> RichBlock:
        return RichBlock(type="anchor", name=name)

    @renders(Section)
    def render_section(
        self,
        children: list[InputRichBlockUnion],
        title: RichTextUnion | None,
        open: bool | None,
        level: int,
    ) -> list[InputRichBlockUnion] | RichBlock:
        if open is not None:
            return RichBlock(
                type="details",
                summary=title if title is not None else "",
                blocks=children,
                is_open=bool(open),
            )
        if title is not None:
            heading = RichBlock(type="heading", text=title, size=max(1, min(6, level)))
            return [heading, *children]
        return children

    @renders(List)
    def render_list(
        self,
        children: list[tuple[Any, bool | None]],
        ordered: bool,
        style: str,
        start: int,
    ) -> RichBlock:
        rich_items: list[InputRichBlockListItemDict] = []
        for idx, (body, checked) in enumerate(children):
            blks: list[InputRichBlockUnion] = (
                body
                if isinstance(body, list)
                else [body if isinstance(body, RichBlock) else RichBlock(type="paragraph", text=body)]
            )
            item: InputRichBlockListItemDict = {"blocks": blks}
            if ordered:
                item["value"] = start + idx
                item["type"] = style
            if checked is not None:
                item["has_checkbox"] = True
                item["is_checked"] = checked
            rich_items.append(item)
        return RichBlock(type="list", items=rich_items)

    @renders(Quote)
    def render_quote(
        self,
        children: list[InputRichBlockUnion],
        expandable: bool,
        credit: RichTextUnion | None,
    ) -> RichBlock:
        q_type = "expandable_blockquote" if expandable else "blockquote"
        if credit is not None:
            return RichBlock(type=q_type, blocks=children, credit=credit)
        return RichBlock(type=q_type, blocks=children)

    @renders(PullQuote)
    def render_pull_quote(self, content: RichTextUnion, credit: RichTextUnion | None) -> RichBlock | None:
        if credit is not None:
            return RichBlock(type="pullquote", text=content, credit=credit)
        return RichBlock(type="pullquote", text=content)

    @renders(CodeBlock)
    def render_code_block(self, code: str, lang: str | None) -> RichBlock:
        if lang is not None:
            return RichBlock(type="pre", text=code, language=lang)
        return RichBlock(type="pre", text=code)
