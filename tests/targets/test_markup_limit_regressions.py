import pytest
from lxml import html
from markdown_it import MarkdownIt

from textcompose import Policy, render
from textcompose.core.errors import LimitError
from textcompose.nodes import Bold, Doc, Emoji, Italic, Link, Math, Media, Paragraph, Text
from textcompose.nodes.inline._internal.parsing import parse_telegram_markdown_v2
from textcompose.targets import (
    GitHubFlavoredMarkdown,
    Plain,
    TelegramEntities,
    TelegramHTML,
    TelegramMarkdownV2,
    count_telegram_entities_chars,
    count_telegram_html_chars,
)


@pytest.mark.parametrize("target", [TelegramEntities, TelegramHTML, TelegramMarkdownV2, GitHubFlavoredMarkdown])
@pytest.mark.parametrize("limit", range(1, 16))
def test_formatted_truncation_preserves_formatting_and_visible_budget(target, limit):
    result = render(Paragraph(Bold("a<&*bcd")), target=target(policy=Policy(max_chars=limit, limit_mode="truncate")))
    if target is TelegramEntities:
        assert count_telegram_entities_chars(result) <= limit
        assert result["text"]
        if limit >= 2:
            assert result["entities"] == [
                {"type": "bold", "offset": 0, "length": count_telegram_entities_chars(result)}
            ]
    elif target is TelegramHTML:
        assert count_telegram_html_chars(result) <= limit
        assert html.fromstring(f"<tc-fragment>{result}</tc-fragment>").text_content()
        if limit >= 2:
            assert result.startswith("<b>") and result.endswith("</b>")
    elif target is TelegramMarkdownV2:
        plain = render(parse_telegram_markdown_v2(result), target=Plain)
        assert len(plain.encode("utf-16-le")) // 2 <= limit
        assert plain
        assert not result.endswith("\\")
        if limit >= 2:
            assert result.startswith("*") and result.endswith("*")
    else:
        rendered_html = MarkdownIt().render(result)
        visible = html.fromstring(f"<tc-fragment>{rendered_html}</tc-fragment>").text_content().strip()
        assert len(visible) <= limit
        assert visible
        if limit >= 2:
            assert "<strong>" in rendered_html


def test_truncation_counts_visible_text_not_tags_or_urls():
    # Visible length of "abcdefgh" is 8; formatting tags do not consume the budget.
    for target, expected in (
        (TelegramHTML, "<b>abcdefgh</b>"),
        (TelegramMarkdownV2, "*abcdefgh*"),
        (GitHubFlavoredMarkdown, "**abcdefgh**"),
    ):
        assert (
            render(Paragraph(Bold("abcdefgh")), target=target(policy=Policy(max_chars=10, limit_mode="truncate")))
            == expected
        )

    # Truncating to 5 visible chars preserves bold formatting across all targets.
    assert (
        render(Paragraph(Bold("abcdefgh")), target=TelegramHTML(policy=Policy(max_chars=5, limit_mode="truncate")))
        == "<b>abcd…</b>"
    )
    assert (
        render(
            Paragraph(Bold("abcdefgh")), target=TelegramMarkdownV2(policy=Policy(max_chars=5, limit_mode="truncate"))
        )
        == "*abcd…*"
    )
    assert (
        render(
            Paragraph(Bold("abcdefgh")),
            target=GitHubFlavoredMarkdown(policy=Policy(max_chars=5, limit_mode="truncate")),
        )
        == "**abcd…**"
    )

    # Long URLs do not eat the character budget.
    long_url = "https://example.com/" + "a" * 5000
    link = Paragraph(Link("abcde", url=long_url))
    assert (
        render(link, target=TelegramHTML(policy=Policy(max_chars=5, limit_mode="truncate")))
        == f'<a href="{long_url}">abcde</a>'
    )
    assert (
        render(link, target=TelegramHTML(policy=Policy(max_chars=4, limit_mode="truncate")))
        == f'<a href="{long_url}">abc…</a>'
    )
    assert render(link, target=TelegramEntities(policy=Policy(max_chars=4, limit_mode="truncate"))) == {
        "text": "abc…",
        "entities": [{"type": "text_link", "offset": 0, "length": 4, "url": long_url}],
    }


def test_html_truncation_keeps_balanced_nested_tags_and_entities():
    view = Paragraph(Bold("a & ", Italic("bcd")), " tail")
    for limit in range(1, 20):
        value = render(view, target=TelegramHTML(policy=Policy(max_chars=limit, limit_mode="truncate")))
        assert count_telegram_html_chars(value) <= limit
        root = html.fromstring(f"<tc-fragment>{value}</tc-fragment>")
        assert root.text_content()
        assert "&amp" not in value or "&amp;" in value


def test_telegram_utf16_limits_handle_surrogate_pairs_and_custom_emoji():
    # Non-BMP emoji "🚀" is 1 Python code point but 2 UTF-16 code units.
    view = Paragraph(Bold("a🚀tail"))

    for target_cls in (TelegramEntities, TelegramHTML, TelegramMarkdownV2):
        strict = target_cls(policy=Policy(max_chars=6, limit_mode="strict"))
        with pytest.raises(LimitError) as exc_info:
            render(view, target=strict)
        assert exc_info.value.limit_name == "max_chars"
        assert exc_info.value.actual == 7
        assert exc_info.value.limit == 6

    # When remaining budget before "…" is 1 unit and next char is 2-unit "🚀", stop before "🚀"
    # and never skip ahead to "tail".
    assert render(view, target=TelegramHTML(policy=Policy(max_chars=3, limit_mode="truncate"))) == "<b>a…</b>"
    assert render(view, target=TelegramHTML(policy=Policy(max_chars=4, limit_mode="truncate"))) == "<b>a🚀…</b>"
    assert render(view, target=TelegramEntities(policy=Policy(max_chars=4, limit_mode="truncate"))) == {
        "text": "a🚀…",
        "entities": [{"type": "bold", "offset": 0, "length": 4}],
    }

    # Custom emoji is atomic: "…" is never placed inside <tg-emoji> or inside the custom_emoji entity.
    emoji_view = Paragraph(Emoji("👍", identifier="123"), "world")
    assert render(emoji_view, target=TelegramHTML(policy=Policy(max_chars=3, limit_mode="truncate"))) == (
        '<tg-emoji emoji-id="123">👍</tg-emoji>…'
    )
    assert render(emoji_view, target=TelegramEntities(policy=Policy(max_chars=3, limit_mode="truncate"))) == {
        "text": "👍…",
        "entities": [{"type": "custom_emoji", "offset": 0, "length": 2, "custom_emoji_id": "123"}],
    }
    assert render(emoji_view, target=TelegramHTML(policy=Policy(max_chars=2, limit_mode="truncate"))) == "…"
    assert render(emoji_view, target=TelegramEntities(policy=Policy(max_chars=2, limit_mode="truncate"))) == {
        "text": "…",
        "entities": [],
    }


def test_raw_html_and_unescaped_mode_truncation():
    class TrustedHTML(str):
        def __html__(self) -> str:
            return self

    raw_view = Paragraph("Hi ", TrustedHTML("<b>trusted <i>markup</i></b>"), " tail")
    assert render(raw_view, target=TelegramHTML(policy=Policy(max_chars=8, limit_mode="truncate"))) == "Hi <b>trus…</b>"
    assert render(raw_view, target=TelegramHTML(policy=Policy(max_chars=14, limit_mode="truncate"))) == (
        "Hi <b>trusted <i>ma…</i></b>"
    )

    # Unescaped TelegramHTML mode preserves raw tags and respects budgets.
    unescaped = TelegramHTML(escape=False, policy=Policy(max_chars=6, limit_mode="truncate"))
    assert render(Text("<b>hello\nworld</b>"), target=unescaped) == "<b>hello…</b>"

    # max_blocks is explicitly rejected on Telegram text/entity targets and GFM.
    for target_cls in (TelegramEntities, TelegramHTML, TelegramMarkdownV2, GitHubFlavoredMarkdown):
        with pytest.raises(ValueError, match="max_blocks"):
            render(Paragraph("hi"), target=target_cls(policy=Policy(max_blocks=1)))


def test_gfm_dom_limits_cover_strict_mode_math_media_and_hard_breaks():
    strict_gfm = GitHubFlavoredMarkdown(policy=Policy(max_chars=4, limit_mode="strict"))
    with pytest.raises(LimitError) as exc_info:
        render(Paragraph(Bold("abcdef")), target=strict_gfm)
    assert exc_info.value.actual == 6
    assert exc_info.value.limit == 4

    # Hard breaks (<br>), math, and image media truncate cleanly on the GFM DOM before Markdown conversion.
    hb_target = GitHubFlavoredMarkdown(hard_breaks=True, policy=Policy(max_chars=5, limit_mode="truncate"))
    hb_out = render(Paragraph("ab\ncdef"), target=hb_target)
    assert "ab" in hb_out and "…" in hb_out

    math_out = render(
        Paragraph(Math("x + y + z")), target=GitHubFlavoredMarkdown(policy=Policy(max_chars=4, limit_mode="truncate"))
    )
    assert math_out == "$x +…$"

    doc_out = render(
        Doc(Media("https://example.com/pic.png", caption="caption"), Paragraph("extra")),
        target=GitHubFlavoredMarkdown(policy=Policy(max_chars=8, limit_mode="truncate")),
    )
    assert "pic.png" in doc_out and "extra" not in doc_out
