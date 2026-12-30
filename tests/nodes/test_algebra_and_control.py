import pytest
from aiogram import types

from textcompose import D, L, render
from textcompose.core.node import Block, Inline
from textcompose.nodes.blocks import Divider, Doc, Paragraph
from textcompose.nodes.control import For, Group, If, Switch
from textcompose.nodes.inline import Bold, Code, Field, Italic, Join, Lines, Md, Opt, Text, Tr
from textcompose.nodes.inline import TelegramHTML as TelegramHTMLNode
from textcompose.targets.gfm import GitHubFlavoredMarkdown
from textcompose.targets.plain import Plain
from textcompose.targets.telegram.html import TelegramHTML
from textcompose.targets.telegram_rich import TelegramRich


def test_group_inline_and_blocks():
    group = Group("A", D.value, "B", sep=" / ", when=D.visible)
    assert render(group, {"visible": True, "value": None}) == "A / B"
    assert render(group, {"visible": False}) == ""
    blocks = Group[Block](Paragraph("First"), Paragraph(D.value), Paragraph("Last"), when=D.visible)
    assert render(blocks, {"visible": True, "value": None}) == "First\n\nLast"
    rich = render(Doc(blocks), {"visible": True, "value": None}, target=TelegramRich)
    assert rich.blocks == [types.InputRichBlockParagraph(text="First"), types.InputRichBlockParagraph(text="Last")]
    assert render(blocks, {"visible": False}) == ""


def test_group_block_separator_and_plain_child():
    group = Group(Paragraph("A"), D.missing, "B", sep="or")
    assert render(group, {}) == "A\n\nor\n\nB"
    rich = render(group, {}, target=TelegramRich)
    assert rich.blocks == [types.InputRichBlockParagraph(text=s) for s in ("A", "or", "B")]
    assert render(Group(Paragraph("A"), "B", sep=Divider())) == "A\n\n---\n\nB"
    assert render(Group(Paragraph("A"), D.missing, sep="or"), {}) == "A"


def test_plus_and_or_operators_flatten_chains() -> None:
    greeting = "Hello, " + Bold(D.name) + "!"
    assert isinstance(greeting, Group)
    assert len(greeting.children) == 3
    assert render(greeting, {"name": "Max"}, target=TelegramHTML) == "Hello, <b>Max</b>!"

    fallback = Text(D.nick) | Bold(D.name) | "Anonymous"
    assert len(fallback.choices) == 3
    assert render(fallback, {"nick": "", "name": None}, target=TelegramHTML) == "Anonymous"
    assert render(fallback, {"nick": None, "name": "Max"}, target=TelegramHTML) == "<b>Max</b>"
    assert render(fallback, {"nick": "m-xim", "name": "Max"}, target=TelegramHTML) == "m-xim"


def test_opt_combinator_hides_static_wrappers_when_dynamic_empty() -> None:
    badge = Bold(D.title) + Opt(" (", Code(D.version), ")")
    assert render(badge, {"title": "TextCompose", "version": "2.0"}, target=TelegramHTML) == (
        "<b>TextCompose</b> (<code>2.0</code>)"
    )
    # When `D.version` is empty/None, literal `" ("` and `")"` disappear completely!
    assert render(badge, {"title": "TextCompose", "version": None}, target=TelegramHTML) == "<b>TextCompose</b>"
    assert render(badge, {"title": "TextCompose", "version": ""}, target=TelegramHTML) == "<b>TextCompose</b>"


def test_join_and_lines_skip_empty_parts() -> None:
    line = Join(" · ", Bold(D.city), D.country, Opt("#", D.zip_code))
    assert render(line, {"city": "Berlin", "country": None, "zip_code": 10115}, target=Plain) == "Berlin · #10115"

    card = Lines(Bold("Line 1"), If(D.extra, "Extra"), "Line 2")
    assert render(card, {"extra": False}, target=TelegramHTML) == "<b>Line 1</b>\nLine 2"


def test_field_combinator_emptiness_and_list_deduplication() -> None:
    f_single = Field("Host", D.host)
    assert render(f_single, {"host": "10.0.0.1"}, target=TelegramHTML) == "<b>Host: </b><code>10.0.0.1</code>"
    assert render(f_single, {"host": None}, target=TelegramHTML) == ""
    assert render(f_single, {"host": ""}, target=TelegramHTML) == ""

    f_list = Field("Tags", D.tags, code=False)
    assert (
        render(f_list, {"tags": ["py", "ai", "py", "", None, "bot"]}, target=TelegramHTML) == "<b>Tags: </b>py, ai, bot"
    )
    assert render(f_list, {"tags": ["", None]}, target=TelegramHTML) == ""


def test_when_and_if_dual_syntax() -> None:
    p = Paragraph("Secret: ", D.secret, when=D.show)
    assert render(p, {"show": False, "secret": "42"}) == ""
    assert render(p, {"show": True, "secret": "42"}) == "Secret: 42"

    # Positional `If(cond, then, else)`
    b1 = If(D.ok, Bold("YES"), Italic("NO"))
    assert render(b1, {"ok": True}, target=TelegramHTML) == "<b>YES</b>"
    assert render(b1, {"ok": False}, target=TelegramHTML) == "<i>NO</i>"

    # Bracketed `If(cond)[block1, block2]`
    b2 = Doc(
        "Header",
        If(D.details)[
            Paragraph("Detail 1"),
            Paragraph("Detail 2"),
        ],
    )
    assert render(b2, {"details": False}, target=Plain) == "Header"
    assert render(b2, {"details": True}, target=Plain) == "Header\n\nDetail 1\n\nDetail 2"

    with pytest.raises(TypeError, match="cannot pass branches in both"):
        _ = If(D.ok, "then")["also bracket"]


def test_switch_dispatch() -> None:
    sw = Switch(D.role, {"admin": Bold("Admin"), "mod": "Moderator"}, default="User")
    assert render(sw, {"role": "admin"}, target=TelegramHTML) == "<b>Admin</b>"
    assert render(sw, {"role": "guest"}, target=TelegramHTML) == "User"


def test_for_modes_nested_loops_and_limit_more() -> None:
    # 1. Default `mode="lines"` -> single Paragraph with `\n`
    lines_for = For(D.items, limit=2, more=lambda rest: Italic(f"...and {rest} more"))[
        L.index + 1, ". ", Bold(L.item.name)
    ]
    data = {"items": [{"name": "A"}, {"name": "B"}, {"name": "C"}, {"name": "D"}]}
    assert render(lines_for, data, target=TelegramHTML) == "1. <b>A</b>\n2. <b>B</b>\n<i>...and 2 more</i>"

    rich_out = render(lines_for, data, target=TelegramRich)
    assert rich_out.blocks is not None
    assert len(rich_out.blocks) == 1
    assert isinstance(rich_out.blocks[0], types.InputRichBlockParagraph)

    # 2. `mode="list"` -> structured List block
    list_for = For(D.items, mode="list", ordered=True)[Bold(L.item.name)]
    assert render(list_for, {"items": [{"name": "First"}, {"name": "Second"}]}, target=GitHubFlavoredMarkdown) == (
        "1. **First**\n2. **Second**"
    )

    # 3. Nested `For` accessing outer `L.parent.item`
    nested = For(D.groups, mode="blocks")[For(L.item.members)[L.parent.item.group, ": ", L.item]]
    gdata = {
        "groups": [
            {"group": "Core", "members": ["Ann", "Bob"]},
            {"group": "QA", "members": ["Eve"]},
        ]
    }
    assert render(nested, gdata, target=Plain) == "Core: Ann\nCore: Bob\n\nQA: Eve"


def test_html_and_md_inline_parsers_across_formats() -> None:
    # Unclosed tags auto-close cleanly, entities decode, works in Plain, GFM, Telegram HTML, and Telegram Rich!
    h = TelegramHTMLNode("Hello <b>world &amp; <i>friends")
    assert render(h, target=Plain) == "Hello world & friends"
    assert render(h, target=GitHubFlavoredMarkdown) == "Hello **world & *friends***"
    assert render(h, target=TelegramHTML) == "Hello <b>world &amp; <i>friends</i></b>"
    rich_h = render(h, target=TelegramRich)
    assert rich_h == types.InputRichMessage(
        blocks=[
            types.InputRichBlockParagraph(
                text=["Hello ", types.RichTextBold(text=["world & ", types.RichTextItalic(text="friends")])]
            )
        ]
    )

    # Inline Markdown parser (`**`, `*`, `` ` ``, `~~`, `||`, `[]()`)
    m = Md("Check **bold**, *italic*, `x < y`, ~~old~~, ||secret||, and [docs](https://example.com)!")
    assert render(m, target=TelegramHTML) == (
        "Check <b>bold</b>, <i>italic</i>, <code>x &lt; y</code>, <s>old</s>, "
        '<tg-spoiler>secret</tg-spoiler>, and <a href="https://example.com">docs</a>!'
    )
    assert render(m, target=TelegramRich) == types.InputRichMessage(
        blocks=[
            types.InputRichBlockParagraph(
                text=[
                    "Check ",
                    types.RichTextBold(text="bold"),
                    ", ",
                    types.RichTextItalic(text="italic"),
                    ", ",
                    types.RichTextCode(text="x < y"),
                    ", ",
                    types.RichTextStrikethrough(text="old"),
                    ", ",
                    types.RichTextSpoiler(text="secret"),
                    ", and ",
                    types.RichTextUrl(text="docs", url="https://example.com"),
                    "!",
                ]
            )
        ]
    )


def test_tr_translation_and_empty_param_suppression() -> None:
    class FakeTranslator:
        def get(self, key: str, locale: str | None = None, **kwargs: object) -> str:
            prefix = f"[{locale}] " if locale else ""
            if key == "greet":
                return f"{prefix}Привет, <b>{kwargs['name']}</b>!"
            return key

    t_node = Tr("greet", name=D.user)
    assert (
        render(t_node, {"user": "<Max>"}, target=TelegramHTML, i18n=FakeTranslator()) == "Привет, <b>&lt;Max&gt;</b>!"
    )
    # Empty parameter hides entire translation!
    assert render(t_node, {"user": ""}, target=TelegramHTML, i18n=FakeTranslator()) == ""
    assert render(t_node, {"user": None}, target=TelegramHTML, i18n=FakeTranslator()) == ""
    # Locale parameter
    t_loc = Tr("greet", locale="en", name="Max")
    assert render(t_loc, target=TelegramHTML, translator=FakeTranslator()) == "[en] Привет, <b>Max</b>!"


def test_operator_conditions_and_fallback_skip_unselected_values() -> None:
    calls: list[str] = []

    def selected(value: str) -> str:
        calls.append(value)
        return value

    conditional = Text(lambda: selected("shown")) & D.visible
    assert render(conditional, {"visible": False}) == ""
    assert calls == []
    assert render(conditional, {"visible": True}) == "shown"
    assert calls == ["shown"]

    calls.clear()
    fallback = Text(D.primary) | Text(lambda: selected("fallback"))
    assert render(fallback, {"primary": "first"}) == "first"
    assert calls == []
    assert render(fallback, {"primary": ""}) == "fallback"
    assert calls == ["fallback"]


@pytest.mark.parametrize("value, expected", [(0, "0"), (False, "False"), ("", "fallback"), (None, "fallback")])
def test_operator_fallback_uses_rendered_emptiness(value, expected) -> None:
    assert render(Text(D.value) | "fallback", {"value": value}) == expected


def test_addition_preserves_conditions_and_dynamic_opt() -> None:
    conditional = Group("A", D.value, when=D.visible)
    view = Opt("[", conditional + "!", "]")
    assert render(view, {"visible": False, "value": "x"}) == "[!]"
    assert render(view, {"visible": True, "value": "x"}) == "[Ax!]"
    assert render(Opt("[", Bold(D.value) + "!", "]"), {"value": None}) == "[!]"


def test_addition_keeps_explicit_group_boundaries_and_block_structure() -> None:
    explicit = Group("a", "b", sep="/")
    view = explicit + Bold("c") + "d"
    assert isinstance(view, Group)
    assert view.children[0] is explicit
    assert render(view, target=TelegramHTML) == "a/b<b>c</b>d"

    conditional = Group("a", when=D.visible) + "b"
    assert render(conditional, {"visible": False}) == "b"
    assert render(conditional, {"visible": True}) == "ab"
    assert render(Paragraph("first") + "second" + Paragraph("third")) == "first\n\nsecond\n\nthird"


def test_addition_preserves_structural_tuple_kind_and_explicit_inline_override() -> None:
    block_group = (Paragraph("first"),) + Text("second")  # noqa: RUF005
    assert block_group.effective_kind is Block

    inline_group = block_group.inline()
    combined = inline_group + Text("third")
    assert combined.effective_kind is Inline
    assert render(combined) == "first\nsecondthird"


def test_inline_addition_uses_target_join_primitive() -> None:
    class CustomPlain(Plain):
        def join_inline(self, parts: list[str], sep: str = "") -> str | None:
            if sep:
                return super().join_inline(parts, sep)
            return "~".join(parts) if parts else None

    assert render(Bold("a") + "b", target=CustomPlain) == "a~b"
