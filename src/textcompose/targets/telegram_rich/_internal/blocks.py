from typing import Any

from aiogram.types import (
    InputRichBlock,
    InputRichBlockAnchor,
    InputRichBlockBlockQuotation,
    InputRichBlockDetails,
    InputRichBlockExpandableBlockQuotation,
    InputRichBlockFooter,
    InputRichBlockList,
    InputRichBlockListItem,
    InputRichBlockParagraph,
    InputRichBlockPreformatted,
    InputRichBlockPullQuotation,
    InputRichBlockSectionHeading,
    InputRichBlockThinking,
    InputRichBlockUnion,
    RichTextUnion,
)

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


class RichBlockRenders:
    # --- Block Semantic Nodes (100% dispatched via `@renders` + automatic `Option` injection!) ---
    @renders(Doc)
    def render_doc(self, children: list[InputRichBlockUnion] | None) -> list[InputRichBlockUnion]:
        return children or []

    @renders(Thinking)
    def render_thinking(self, content: RichTextUnion) -> InputRichBlockThinking:
        return InputRichBlockThinking(text=content)

    @renders(Paragraph)
    def render_paragraph(self, content: RichTextUnion) -> InputRichBlockParagraph | None:
        return InputRichBlockParagraph(text=content)

    @renders(Footer)
    def render_footer(self, content: RichTextUnion) -> InputRichBlockFooter | None:
        return InputRichBlockFooter(text=content)

    @renders(Heading)
    def render_heading(self, content: RichTextUnion, level: int) -> InputRichBlockSectionHeading | None:
        return InputRichBlockSectionHeading(text=content, size=max(1, min(6, level)))

    @renders(Anchor)
    def render_anchor(self, name: str) -> InputRichBlockAnchor:
        return InputRichBlockAnchor(name=name)

    @renders(Section)
    def render_section(
        self,
        children: list[InputRichBlockUnion],
        title: RichTextUnion | None,
        open: bool | None,
        level: int,
    ) -> list[InputRichBlockUnion] | InputRichBlockDetails:
        if open is not None:
            return InputRichBlockDetails(
                summary=title if title is not None else "",
                blocks=children,
                is_open=bool(open),
            )
        if title is not None:
            heading = InputRichBlockSectionHeading(text=title, size=max(1, min(6, level)))
            return [heading, *children]
        return children

    @renders(List)
    def render_list(
        self,
        children: list[tuple[Any, bool | None]],
        ordered: bool,
        style: str,
        start: int,
    ) -> InputRichBlockList:
        rich_items: list[InputRichBlockListItem] = []
        for idx, (body, checked) in enumerate(children):
            blks = (
                body
                if isinstance(body, list)
                else [body if isinstance(body, InputRichBlock) else InputRichBlockParagraph(text=body)]
            )
            rich_items.append(
                InputRichBlockListItem(
                    blocks=blks,
                    value=(start + idx) if ordered else None,
                    type=style if ordered else None,
                    has_checkbox=True if checked is not None else None,
                    is_checked=checked,
                )
            )
        return InputRichBlockList(items=rich_items)

    @renders(Quote)
    def render_quote(
        self,
        children: list[InputRichBlockUnion],
        expandable: bool,
        credit: RichTextUnion | None,
    ) -> InputRichBlockBlockQuotation | InputRichBlockExpandableBlockQuotation:
        quote_type = InputRichBlockExpandableBlockQuotation if expandable else InputRichBlockBlockQuotation
        return quote_type(blocks=children, credit=credit)

    @renders(PullQuote)
    def render_pull_quote(
        self, content: RichTextUnion, credit: RichTextUnion | None
    ) -> InputRichBlockPullQuotation | None:
        return InputRichBlockPullQuotation(text=content, credit=credit)

    @renders(CodeBlock)
    def render_code_block(self, code: str, lang: str | None) -> InputRichBlockPreformatted:
        return InputRichBlockPreformatted(text=code, language=lang)
