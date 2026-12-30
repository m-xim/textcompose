import json
from dataclasses import replace
from typing import Any

import pytest
from aiogram import Bot, types
from aiogram.methods import SendRichMessage

from textcompose import D, compile, render
from textcompose.core.errors import ComposeError
from textcompose.core.format import Target
from textcompose.core.node import Block, Inline
from textcompose.core.registry import renders, resolves
from textcompose.nodes.blocks import (
    H1,
    H2,
    Anchor,
    Button,
    Buttons,
    Cell,
    CodeBlock,
    Divider,
    Doc,
    Footer,
    Gallery,
    Item,
    List,
    Map,
    Media,
    MediaAttrs,
    Native,
    Paragraph,
    PullQuote,
    Quote,
    Row,
    Section,
    Table,
    TableStyle,
    Thinking,
)
from textcompose.nodes.control import Group
from textcompose.nodes.inline import Bold, Code, Emoji, Field, Italic, Link, Math, Mention, Ref, Time
from textcompose.nodes.loop import For
from textcompose.targets.gfm import GitHubFlavoredMarkdown
from textcompose.targets.plain import Plain
from textcompose.targets.telegram.html import TelegramHTML
from textcompose.targets.telegram.markdown_v2 import TelegramMarkdownV2
from textcompose.targets.telegram_rich import TelegramRich
from textcompose.targets.telegram_rich.extensions import ButtonOpts, MediaOpts


def test_media_options_bind_once_and_read_runtime_data() -> None:
    credits: list[str] = []

    class CustomRich(TelegramRich):
        @resolves(str)
        def bind_string(self, value: str) -> str:
            if value == "Author":
                credits.append(value)
            return value

    view = Media("video.mp4").with_(MediaAttrs(credit="Author", width=D.width))
    renderer = compile(view, CustomRich)
    assert credits == ["Author"]

    for width in (320, 640):
        rendered = renderer({"width": width})
        assert rendered.blocks is not None
        block = rendered.blocks[0]
        assert isinstance(block, types.InputRichBlockVideo)
        assert block.caption is not None
        assert (block.caption.credit, block.video.width) == ("Author", width)
    assert credits == ["Author"]


def test_divider_and_thinking_use_registered_render_handlers() -> None:
    class CustomPlain(Plain):
        @renders(Divider)
        def custom_divider(self) -> str:
            return "custom divider"

        @renders(Thinking)
        def custom_thinking(self, content: str) -> str:
            return f"[{content}]"

    doc = Doc(Divider(), Paragraph("Start"), Divider(), Divider(), Thinking("Working"), Paragraph("End"))
    assert render(doc, target=CustomPlain) == "Start\n\ncustom divider\n\nEnd"
    assert render(doc, target=CustomPlain, draft=True) == "Start\n\ncustom divider\n\n[Working]\n\nEnd"


@pytest.mark.parametrize("target", [Plain, TelegramHTML, GitHubFlavoredMarkdown, TelegramMarkdownV2])
def test_thinking_has_a_common_text_fallback(target: type[Target[str]]) -> None:
    view = Doc(Paragraph("Start"), Thinking("Working"), Paragraph("End"))
    assert render(view, target=target) == "Start\n\nEnd"
    assert render(view, target=target, draft=True) == "Start\n\nWorking\n\nEnd"


def test_section_dual_syntax_and_empty_body_suppression() -> None:
    # 1. `Section("Title", open=False)[...]`
    sec = Section("Geo", open=False)[
        Field("City", D.city),
        Field("ZIP", D.zip_code),
    ]
    assert sec.title == "Geo"
    # When all inner fields are empty, the entire Section (including "Geo" title!) is hidden
    assert render(sec, {"city": None, "zip_code": None}, target=Plain) == ""
    assert render(sec, {"city": None, "zip_code": None}, target=TelegramRich) == types.InputRichMessage(blocks=[])

    # Non-empty body -> renders heading/details across formats
    data = {"city": "Tokyo", "zip_code": None}
    assert (
        render(sec, data, target=GitHubFlavoredMarkdown)
        == "<details>\n<summary>Geo</summary>\n\n**City:** `Tokyo`\n</details>"
    )
    assert render(sec, data, target=TelegramRich) == types.InputRichMessage(
        blocks=[
            types.InputRichBlockDetails(
                summary="Geo",
                blocks=[
                    types.InputRichBlockParagraph(
                        text=[types.RichTextBold(text="City: "), types.RichTextCode(text="Tokyo")]
                    )
                ],
                is_open=False,
            )
        ]
    )

    # Passing children in both `()` and `[]` raises TypeError
    with pytest.raises(TypeError, match="cannot pass children in both"):
        _ = Section(Paragraph("a"), Paragraph("b"))[Paragraph("c")]


def test_block_stream_without_markers_returns_an_independent_list() -> None:
    from textcompose.core.runtime.block_stream import normalize_block_stream

    blocks = ["first", "second"]
    normalized = normalize_block_stream(blocks)
    assert normalized == blocks
    assert normalized is not blocks


def test_smart_divider_and_footer_normalization_in_one_place() -> None:
    doc = Doc(
        Divider(),  # leading -> stripped
        Divider(),  # leading -> stripped
        H1("Report"),
        Divider(),
        Divider(),  # duplicate adjacent -> collapsed into one!
        "Auto-paragraph inline string",
        Quote(expandable=True, credit="Author")[
            Divider(),  # leading inside quote -> stripped
            "First quoted line",
            Divider(),  # inside quote -> rendered as text rule `"———"`, NOT structural block divider!
            "Second quoted line",
            Divider(),  # trailing inside quote -> stripped
        ],
        Divider(),  # adjacent to Footer's auto-divider -> collapsed into a single divider!
        Footer("Generated by TextCompose"),
        Divider(),  # trailing -> stripped
    )

    assert render(doc, target=Plain) == (
        "Report\n\n"
        "---\n\n"
        "Auto-paragraph inline string\n\n"
        "│ First quoted line\n"
        "│\n"
        "│ ———\n"
        "│\n"
        "│ Second quoted line\n"
        "— Author\n\n"
        "---\n\n"
        "Generated by TextCompose"
    )

    rich = render(doc, target=TelegramRich)
    assert rich.blocks == [
        types.InputRichBlockSectionHeading(text="Report", size=1),
        types.InputRichBlockDivider(),
        types.InputRichBlockParagraph(text="Auto-paragraph inline string"),
        types.InputRichBlockExpandableBlockQuotation(
            blocks=[
                types.InputRichBlockParagraph(text="First quoted line"),
                types.InputRichBlockParagraph(text="———"),
                types.InputRichBlockParagraph(text="Second quoted line"),
            ],
            credit="Author",
        ),
        types.InputRichBlockDivider(),
        types.InputRichBlockFooter(text="Generated by TextCompose"),
    ]


def test_lists_numbering_styles_and_checkboxes() -> None:
    lst = List(ordered=True, style="i", start=1)[
        Item("Setup", checked=True),
        Item("Deploy", checked=False),
        "Verify",
    ]
    assert render(lst, target=Plain) == "i. [x] Setup\nii. [ ] Deploy\niii. Verify"
    rich_lst = render(lst, target=TelegramRich)
    assert rich_lst.blocks == [
        types.InputRichBlockList(
            items=[
                types.InputRichBlockListItem(
                    blocks=[types.InputRichBlockParagraph(text="Setup")],
                    value=1,
                    type="i",
                    has_checkbox=True,
                    is_checked=True,
                ),
                types.InputRichBlockListItem(
                    blocks=[types.InputRichBlockParagraph(text="Deploy")],
                    value=2,
                    type="i",
                    has_checkbox=True,
                    is_checked=False,
                ),
                types.InputRichBlockListItem(blocks=[types.InputRichBlockParagraph(text="Verify")], value=3, type="i"),
            ],
        )
    ]


def test_table_strict_inline_cells_and_multi_format_output() -> None:
    # Block inside Cell must raise ComposeError!
    bad_cell_child: Any = Paragraph("not allowed")
    bad_table = Table(Row(Cell(bad_cell_child)))
    with pytest.raises(ComposeError, match="Paragraph has kind Block and cannot be placed inside an Inline slot"):
        render(bad_table, target=Plain)

    tbl = Table(
        headers=("Name", "Score"),
        align=("left", "right"),
        caption="Leaderboard",
    )[
        Row("Alice", Bold("98")),
        Row("Bob", "75"),
    ].with_(TableStyle(compact=True, striped=True))

    md_out = render(tbl, target=GitHubFlavoredMarkdown)
    assert "Leaderboard" in md_out
    assert "| Name  | Score  |" in md_out
    assert "| :---- | -----: |" in md_out
    assert "| Alice | **98** |" in md_out

    rich_tbl = render(tbl, target=TelegramRich)
    assert rich_tbl.blocks is not None
    blk = rich_tbl.blocks[0]
    assert isinstance(blk, types.InputRichBlockTable)
    assert blk.is_compact is True
    assert blk.is_striped is True
    assert blk.caption == "Leaderboard"
    assert blk.cells[0][0] == types.RichBlockTableCell(
        text="Name", is_header=True, align="left", valign="top", colspan=1, rowspan=1
    )
    assert blk.cells[1][1] == types.RichBlockTableCell(
        text=types.RichTextBold(text="98"), is_header=False, align="right", valign="top", colspan=1, rowspan=1
    )


def test_media_auto_detection_gallery_map_buttons_math_and_links() -> None:
    doc = Doc(
        Media("https://cdn.example.com/demo.gif", caption="Demo").with_(
            MediaOpts(spoiler=True), MediaAttrs(credit="TASS", width=640, height=480)
        ),
        Media("https://cdn.example.com/note.opus"),
        Gallery(layout="slideshow", caption="Album")[
            Media("https://cdn.example.com/1.jpg"),
            Media("https://cdn.example.com/2.png"),
        ],
        Map((55.7558, 37.6173), zoom=14, caption="Moscow"),
        Buttons(per_row=2, align="center")[
            Button("Open", url="https://example.com"),
            Button("Copy").with_(ButtonOpts(copy_text="PROMO2026", style="primary")),
            Button("Next").with_(ButtonOpts(callback_data="page:2")),
        ],
        Paragraph(
            Link("Site", url="https://example.com"),
            " | ",
            Link("Mail", url="mailto:hi@example.com"),
            " | ",
            Link("Call", url="tel:+123456"),
            " | ",
            Ref("Top", name="top"),
            " | ",
            Math("E = mc^2"),
            Mention("Alice", identifier=123),
            Emoji("⭐", identifier="321"),
            Time(1_700_000_000, fmt="dt", text="Launch"),
        ),
        Math[Block](r"\int_0^1 x^2 dx"),
        Anchor("top"),
        PullQuote("Simplicity is prerequisite for reliability.", credit="Dijkstra"),
        CodeBlock("print('hi <world>')", lang="python"),
    )

    rich = render(doc, target=TelegramRich)
    assert rich.blocks is not None
    animation, voice, slideshow, location, buttons, next_button = rich.blocks[:6]
    assert isinstance(animation, types.InputRichBlockAnimation)
    assert animation.animation.has_spoiler is True
    assert animation.animation.width == 640
    assert animation.caption == types.RichBlockCaption(text="Demo", credit="TASS")
    assert isinstance(voice, types.InputRichBlockVoiceNote)
    assert isinstance(slideshow, types.InputRichBlockSlideshow)
    assert len(slideshow.blocks) == 2
    assert isinstance(location, types.InputRichBlockMap)
    assert location.location.latitude == 55.7558

    assert isinstance(buttons, types.InputRichBlockButtons)
    assert isinstance(next_button, types.InputRichBlockButtons)
    assert [len(buttons.buttons), len(next_button.buttons)] == [2, 1]
    assert buttons.buttons[1].copy_text == types.CopyTextButton(text="PROMO2026")

    links_para = rich.blocks[6]
    assert isinstance(links_para, types.InputRichBlockParagraph)
    assert isinstance(links_para.text, list)
    assert types.RichTextUrl(text="Site", url="https://example.com") in links_para.text
    assert types.RichTextEmailAddress(text="Mail", email_address="hi@example.com") in links_para.text
    assert types.RichTextPhoneNumber(text="Call", phone_number="+123456") in links_para.text
    assert types.RichTextAnchorLink(text="Top", anchor_name="top") in links_para.text
    assert types.RichTextMathematicalExpression(expression="E = mc^2") in links_para.text
    assert types.RichTextUrl(text="Alice", url="tg://user?id=123") in links_para.text
    assert types.RichTextCustomEmoji(alternative_text="⭐", custom_emoji_id="321") in links_para.text
    assert types.RichTextDateTime(text="Launch", unix_time=1_700_000_000, date_time_format="dt") in links_para.text

    assert rich.blocks[7] == types.InputRichBlockMathematicalExpression(expression=r"\int_0^1 x^2 dx")
    assert rich.blocks[8] == types.InputRichBlockAnchor(name="top")
    assert rich.blocks[9] == types.InputRichBlockPullQuotation(
        text="Simplicity is prerequisite for reliability.",
        credit="Dijkstra",
    )
    assert rich.blocks[10] == types.InputRichBlockPreformatted(text="print('hi <world>')", language="python")

    bot = Bot("123:TEST")
    method = SendRichMessage(chat_id=123, rich_message=rich)
    payload = json.loads(bot.session.prepare_value(method.model_dump()["rich_message"], bot, {}))
    assert payload["blocks"][0]["animation"]["media"] == "https://cdn.example.com/demo.gif"
    assert payload["blocks"][2]["blocks"][0]["type"] == "photo"
    assert payload["blocks"][4]["buttons"][1]["copy_text"] == {"text": "PROMO2026"}
    assert payload["blocks"][6]["text"][0]["type"] == "url"
    parsed = SendRichMessage.model_validate({"chat_id": 123, "rich_message": payload})
    assert json.loads(bot.session.prepare_value(parsed.model_dump()["rich_message"], bot, {})) == payload

    # Same document renders cleanly in HTML, GitHub Flavored Markdown, Telegram MarkdownV2, and Plain!
    html_out = render(doc, target=TelegramHTML)
    assert "<pre><code class=\"language-python\">print('hi &lt;world&gt;')</code></pre>" in html_out
    assert "<pre>\\int_0^1 x^2 dx</pre>" in html_out
    mdv2_out = render(doc, target=TelegramMarkdownV2)
    assert "```python\nprint('hi <world>')\n```" in mdv2_out


def test_three_representation_levels_inline_kindalias_and_as_format() -> None:
    # 1. `List[Inline](...)` and `Section[Inline](...)` via KindAlias
    inline_sec = Section[Inline]("Stack")[List[Inline](Bold("Python 3.14"), Code("magic-filter")),]
    para = Paragraph(inline_sec)
    assert render(para, target=TelegramHTML) == "<b>Stack</b>\n• <b>Python 3.14</b>\n• <code>magic-filter</code>"
    rich_para = render(para, target=TelegramRich)
    assert rich_para.blocks is not None
    assert len(rich_para.blocks) == 1
    assert isinstance(rich_para.blocks[0], types.InputRichBlockParagraph)

    # 2. `.inline()` lowers any block node while keeping live styles
    q_inline = Quote("Line 1", Bold("Line 2"), credit="Me").inline()
    assert render(Paragraph(q_inline), target=TelegramHTML) == "Line 1\n<b>Line 2</b>\n— Me"

    # 3. `.as_(Plain)` strips styles to plain string; `.as_(GitHubFlavoredMarkdown)` embeds raw Markdown inside HTML escaped!
    styled = Bold("Important <tag>") + " & " + Italic("note")
    assert render(Paragraph(styled.as_(Plain)), target=TelegramHTML) == "Important &lt;tag&gt; &amp; note"
    assert (
        render(Code(styled.as_(GitHubFlavoredMarkdown)), target=TelegramHTML)
        == "<code>**Important \\&lt;tag&gt;** &amp; *note*</code>"
    )


def test_with_kind_clones_and_lowers_block_nodes() -> None:
    doc = Doc(Paragraph("first"), Paragraph(Bold("second")))
    inline = doc.with_kind(Inline)
    assert inline is not doc
    assert type(inline) is Doc
    assert doc.effective_kind is Block
    assert inline.effective_kind is Inline
    assert inline.with_kind(Inline) is inline
    assert inline.with_kind(Block).effective_kind is Block
    assert render(inline, target=TelegramHTML) == "first\n<b>second</b>"
    assert render(inline, target=TelegramRich) == render(doc.inline(), target=TelegramRich)
    assert render(inline, target=TelegramRich).blocks == [
        types.InputRichBlockParagraph(text=["first\n", types.RichTextBold(text="second")])
    ]
    assert render(Paragraph(inline.inline()), target=TelegramRich) == render(inline, target=TelegramRich)


def test_with_kind_matches_dual_kind_aliases() -> None:
    for ordinary, explicit in (
        (List("a", "b"), List[Inline]("a", "b")),
        (Section("title", "body"), Section[Inline]("title", "body")),
    ):
        for target in (TelegramHTML, TelegramRich):
            assert render(ordinary.with_kind(Inline), target=target) == render(explicit, target=target)


def test_inline_dual_kind_nodes_accept_block_children() -> None:
    cases = (
        (Group(Paragraph("a"), Paragraph("b")), "a\nb"),
        (List(Paragraph("a")), "• a"),
        (Section(Paragraph("a"), title="X"), "<b>X</b>\na"),
        (For([1], Paragraph("a")), "a"),
    )
    for node, expected in cases:
        assert render(node.inline(), target=TelegramHTML) == expected
        assert len(render(node.inline(), target=TelegramRich).blocks or []) == 1

    group = Group(Paragraph("a"), Paragraph("b"), sep=D.separator)
    alias = Group[Inline](Paragraph("a"), Paragraph("b"), sep=D.separator)
    assert render(group.with_kind(Inline), {"separator": " & "}, target=TelegramHTML) == "a &amp; b"
    assert render(group.with_kind(Inline), {"separator": " / "}, target=TelegramRich) == render(
        alias, {"separator": " / "}, target=TelegramRich
    )


def test_telegram_rich_draft_thinking_native_and_budgets() -> None:
    stream_view = Doc()[
        H2("Answer"),
        Thinking("Generating response…"),
        Paragraph(D.answer),
        Paragraph("Extra block beyond max_blocks"),
        Paragraph("Another extra block"),
    ]

    # Draft mode (`draft=True`) includes `InputRichBlockThinking`
    target = TelegramRich(policy=replace(TelegramRich.default_policy, max_blocks=3, max_chars=25))
    draft_msg = stream_view.render({"answer": ""}, target=target, draft=True)
    assert draft_msg.blocks is not None
    assert any(isinstance(b, types.InputRichBlockThinking) for b in draft_msg.blocks)

    # Final mode (`draft=False`) automatically drops `Thinking` and enforces `max_blocks` / `max_chars`
    final_msg = stream_view.render(
        {"answer": "This is a very long final answer that exceeds twenty-five chars"},
        target=target,
        draft=False,
    )
    assert final_msg.blocks is not None
    assert not any(isinstance(b, types.InputRichBlockThinking) for b in final_msg.blocks)
    assert len(final_msg.blocks) <= 3
    # Verify character truncation added ellipsis
    p_blk = final_msg.blocks[1]
    assert isinstance(p_blk, types.InputRichBlockParagraph)
    assert isinstance(p_blk.text, str) and p_blk.text.endswith("…")

    ready_block: Any = types.InputRichBlockParagraph(text=types.RichTextBold(text="Ready"))
    mixed_doc = Doc(Paragraph("TextCompose"), ready_block)
    mixed_rich = render(mixed_doc, target=TelegramRich)
    assert mixed_rich.blocks == [types.InputRichBlockParagraph(text="TextCompose"), ready_block]

    # `Native(...)` works in `TelegramRich` and fails cleanly in `HTML`
    native_view = Doc(
        Native(types.InputRichBlockDetails, summary=Bold("Details"), blocks=[Paragraph("Inner")], is_open=True)
    )
    native_rich = render(native_view, target=TelegramRich)
    assert native_rich.blocks is not None
    assert isinstance(native_rich.blocks[0], types.InputRichBlockDetails)
    assert native_rich.blocks[0].summary == types.RichTextBold(text="Details")

    with pytest.raises(
        ComposeError, match="Native\\(InputRichBlockDetails\\) is not compatible with format TelegramHTML"
    ):
        render(native_view, target=TelegramHTML)


def test_native_kind_uses_type_parameter_and_preserves_model_fields() -> None:
    from textcompose.core.node import Block, Inline
    from textcompose.nodes.blocks import Native

    default = Native(dict, kind="model field")
    inline = Native[Inline](dict, kind="model field")

    assert default.effective_kind is Block
    assert inline.effective_kind is Inline
    assert inline.fields["kind"] == "model field"
