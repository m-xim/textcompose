import pytest

import textcompose as tc
from textcompose.core.policy import Policy
from textcompose.nodes import Bold, Italic, Link, Paragraph, Spoiler
from textcompose.targets import TelegramHTML
from textcompose.targets.telegram import _dom


@pytest.mark.parametrize(
    "view",
    [
        Paragraph("Привет, ", Bold(Italic("<Ада> &")), "!"),
        Bold("", Italic(None), Spoiler(" \u00a0 ")),
        Paragraph("  ", Bold("x"), " \"'&amp;<>\n"),
        Paragraph(Bold("x\r\ny\x00z")),
        Paragraph(Link(Link("text", url="/inner"), url="/outer")),
    ],
)
def test_dom_compilation_matches_general_compiler(view):
    assert tc.compile(view, TelegramHTML)() == tc.compile(view, TelegramHTML, policy=Policy())()


def test_literal_widgets_serialize_once_without_parsing(monkeypatch):
    from textcompose.targets import html

    def unexpected_parse(*args, **kwargs):
        pytest.fail("Literal widgets should not need an HTML parser")

    monkeypatch.setattr(html.html, "fragment_fromstring", unexpected_parse)
    calls = []
    serialize = _dom.serialize

    def record(fragment):
        calls.append(fragment)
        return serialize(fragment)

    monkeypatch.setattr(_dom, "serialize", record)
    renderer = tc.compile(Paragraph("Hi ", Bold(Italic("<Ada>"))), TelegramHTML)
    assert renderer() == renderer() == "Hi <b><i>&lt;Ada&gt;</i></b>"
    assert len(calls) == 1


def test_dynamic_html_remains_contextual():
    class Raw:
        def __html__(self):
            return "</b>tail"

    renderer = tc.compile(Paragraph(Bold(tc.D.content)), TelegramHTML)
    assert renderer({"content": Raw()}) == "<b>tail</b>"
    assert renderer({"content": "<Ada>"}) == "<b>&lt;Ada&gt;</b>"
