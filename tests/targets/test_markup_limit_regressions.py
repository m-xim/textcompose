import pytest
from markdown_it import MarkdownIt

from textcompose import Policy, render
from textcompose.nodes import Bold, Paragraph
from textcompose.nodes.inline._internal.parsing import parse_telegram_markdown_v2
from textcompose.targets import GitHubFlavoredMarkdown, Plain, TelegramHTML, TelegramMarkdownV2


@pytest.mark.parametrize("target", [TelegramHTML, TelegramMarkdownV2, GitHubFlavoredMarkdown])
@pytest.mark.parametrize("limit", range(1, 16))
def test_formatted_truncation_produces_complete_safe_markup(target, limit):
    result = render(Paragraph(Bold("a<&*bcd")), target=target(policy=Policy(max_chars=limit, limit_mode="truncate")))
    assert len(result) <= limit
    if target is TelegramHTML:
        from lxml import html

        assert html.fragment_fromstring(result, create_parent="div").text_content()
        assert "<b>" not in result or "</b>" in result
    elif target is TelegramMarkdownV2:
        assert render(parse_telegram_markdown_v2(result), target=Plain)
        assert not result.endswith("\\")
    else:
        assert MarkdownIt().render(result)


def test_html_truncation_retains_format_when_it_fits():
    target = TelegramHTML(policy=Policy(max_chars=10, limit_mode="truncate"))
    assert render(Paragraph(Bold("abcdefgh")), target=target) == "<b>ab…</b>"


def test_html_truncation_keeps_balanced_nested_tags_and_entities():
    from lxml import html

    from textcompose.nodes import Italic

    view = Paragraph(Bold("a & ", Italic("bcd")), " tail")
    for limit in range(1, 40):
        value = render(view, target=TelegramHTML(policy=Policy(max_chars=limit, limit_mode="truncate")))
        assert len(value) <= limit
        root = html.fragment_fromstring(value, create_parent="div")
        assert root.text_content()
        assert "&amp" not in value or "&amp;" in value
