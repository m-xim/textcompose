import pytest

from textcompose import render
from textcompose.nodes import Bold, Button, Buttons, Italic, Link, Text, Time
from textcompose.nodes import TelegramHTML as TelegramHTMLNode
from textcompose.nodes import TelegramMarkdownV2 as MarkdownInput
from textcompose.targets import Plain, TelegramHTML, TelegramMarkdownV2


def test_button_label_is_escaped_once_in_markdown_v2() -> None:
    assert render(Buttons(Button("a.b_[😀]")), target=TelegramMarkdownV2) == r"\[a\.b\_\[😀\]\]"


def test_generated_time_fallback_is_escaped_in_markdown_v2() -> None:
    result = render(Time(0), target=TelegramMarkdownV2)
    label = result.split("](", 1)[0]
    assert r"\-" in label
    assert render(MarkdownInput(result), target=Plain) == render(Time(0), target=Plain)


def test_nested_html_to_markdown_and_back_preserves_content_and_formatting() -> None:
    source = '<b>Привет 😀 &amp; <i>мир</i></b> <a href="https://example.com/?a=1&amp;b=2">ссылка</a>'
    markdown = render(TelegramHTMLNode(source), target=TelegramMarkdownV2)
    assert render(MarkdownInput(markdown), target=TelegramHTML) == source


@pytest.mark.parametrize("value", ["a.b_[x]!", "😀 е\u0301 漢字", r"back\\slash & <tag>"])
def test_plain_text_survives_html_and_markdown_inputs(value: str) -> None:
    node = Text(value)
    html = render(node, target=TelegramHTML)
    markdown = render(node, target=TelegramMarkdownV2)
    assert render(TelegramHTMLNode(html), target=Plain) == value
    assert render(MarkdownInput(markdown), target=Plain) == value


def test_nested_formatting_and_url_are_preserved_across_html_input() -> None:
    node = Bold("A ", Italic("😀"), " ", Link("x & y", url="https://example.com/?a=1&b=2"))
    html = render(node, target=TelegramHTML)
    assert render(TelegramHTMLNode(html), target=TelegramHTML) == html
