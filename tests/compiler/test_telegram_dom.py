import pytest
from lxml import html as lxml_html

import textcompose as tc
from textcompose.core.policy import Policy
from textcompose.nodes import Bold, Italic, Link, Paragraph, Spoiler
from textcompose.nodes import TelegramHTML as TelegramHTMLNode
from textcompose.targets import TelegramEntities, TelegramHTML, TelegramMarkdownV2


@pytest.mark.parametrize(
    "view",
    [
        Paragraph("Привет, ", Bold(Italic("<Ада> &")), "!"),
        Bold("", Italic(None), Spoiler(" \u00a0 ")),
        Paragraph("  ", Bold("x"), " \"'&amp;<>\n"),
        Paragraph(Bold("x\r\ny\x00z")),
        Paragraph(Link(Bold("text"), url="/outer")),
    ],
)
def test_telegram_tree_compilation_folds_static_constants(view):
    default_renderer = tc.compile(view, TelegramHTML)
    assert default_renderer.is_constant
    assert default_renderer() == tc.compile(view, TelegramHTML, policy=Policy())()


def test_builtin_widgets_never_invoke_lxml_html_parser(monkeypatch):
    def unexpected_parse(*args, **kwargs):
        pytest.fail("Built-in Telegram widgets must not invoke lxml HTML parsing")

    monkeypatch.setattr(lxml_html, "fromstring", unexpected_parse)
    monkeypatch.setattr(lxml_html, "fragment_fromstring", unexpected_parse)

    static_renderer = tc.compile(Paragraph("Hi ", Bold(Italic("<Ada>"))), TelegramHTML)
    assert static_renderer() == "Hi <b><i>&lt;Ada&gt;</i></b>"

    dynamic_renderer = tc.compile(Paragraph("Hi ", Bold(Italic(tc.D.name))), TelegramHTML)
    assert dynamic_renderer({"name": "<Ada> & 🚀"}) == "Hi <b><i>&lt;Ada&gt; &amp; 🚀</i></b>"

    entities_renderer = tc.compile(Paragraph("Hi ", Bold(Italic(tc.D.name))), TelegramEntities)
    assert entities_renderer({"name": "Ada"}) == {
        "text": "Hi Ada",
        "entities": [
            {"type": "bold", "offset": 3, "length": 3},
            {"type": "italic", "offset": 3, "length": 3},
        ],
    }

    md_renderer = tc.compile(Paragraph("Hi ", Bold(Italic(tc.D.name))), TelegramMarkdownV2)
    assert md_renderer({"name": "Ada!"}) == "Hi *_\rAda\\!_\r*"


def test_parsed_markup_node_recovers_stray_closing_tags():
    renderer = tc.compile(Paragraph(Bold(TelegramHTMLNode(tc.D.content))), TelegramHTML)
    assert renderer({"content": "</b>tail"}) == "<b>tail</b>"
    assert renderer({"content": "<b>Ada</b>"}) == "<b><b>Ada</b></b>"
