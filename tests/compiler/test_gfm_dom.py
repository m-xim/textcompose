import pytest
from lxml.html import HtmlElement

import textcompose as tc
from textcompose.core.policy import Policy
from textcompose.nodes import Bold, Code, Italic, Mark, Mention, Paragraph, Spoiler, Strike, Sub, Sup, Underline
from textcompose.targets import GitHubFlavoredMarkdown


@pytest.mark.parametrize(
    "view",
    [
        Paragraph("Hi ", Bold(Italic("<Ada> &")), "!"),
        Bold("", Italic(None)),
        Paragraph(Underline("a"), Strike("b"), Sub("c"), Sup("d")),
        Paragraph(Bold("a\r\nb")),
        Paragraph("  ", Bold("a\n\nb"), " "),
        Paragraph(Code("a ` b"), " ", Mark(Bold("marked")), Spoiler(" hidden"), Mention(" Alice")),
    ],
)
def test_dom_compilation_matches_general_compiler(view):
    assert tc.compile(view, GitHubFlavoredMarkdown)() == tc.compile(view, GitHubFlavoredMarkdown, policy=Policy())()


def test_dynamic_content_uses_dom_path():
    view = Paragraph(Bold(tc.D.name))
    renderer = tc.compile(view, GitHubFlavoredMarkdown)
    assert renderer({"name": "Ada"}) == "**Ada**"
    assert renderer({"name": "Bob"}) == "**Bob**"


def test_gfm_intermediate_values_are_lxml_fragments():
    target = GitHubFlavoredMarkdown()
    content = target.escape("<Ada> &")
    assert isinstance(content, HtmlElement)
    bold = target.render_bold(content)
    assert isinstance(bold, HtmlElement)
    assert bold.tag == "strong"
    assert bold.text == "<Ada> &"
    assert content.text == "<Ada> &"


def test_custom_gfm_renderer_can_return_lxml_element():
    from copy import deepcopy

    from textcompose.core.registry import renders

    class CustomGFM(GitHubFlavoredMarkdown):
        @renders(Bold)
        def custom_bold(self, content):
            node = deepcopy(content)
            node.tag = "strong"
            return node

    view = Paragraph(Bold(tc.D.name))
    assert tc.render(view, {"name": "Ada & Bob"}, target=CustomGFM) == "**Ada & Bob**"
    assert tc.render(Bold("Ada"), target=CustomGFM) == "**Ada**"


def test_dynamic_document_uses_dom_without_reparsing_intermediate_html(monkeypatch):
    from textcompose.nodes import Button, Buttons, CodeBlock, Doc, Item, List, Quote, Section
    from textcompose.targets._internal import gfm_fragment

    view = Doc(
        Section(
            Paragraph("Hello ", Bold(tc.D.name)),
            List(Item(tc.D.name, checked=True)),
            Quote(Paragraph(Italic(tc.D.name))),
            CodeBlock(tc.D.code, lang="python"),
            Buttons(Button("Go", url="https://example.com")),
            title="Details",
            open=True,
        )
    )

    def unexpected_parse(*args, **kwargs):
        raise AssertionError("Built-in nodes must not parse intermediate HTML")

    monkeypatch.setattr(gfm_fragment.html, "fragment_fromstring", unexpected_parse)
    renderer = tc.compile(view, GitHubFlavoredMarkdown)
    first = renderer({"name": "Ada & Bob", "code": "x < 1"})
    second = renderer({"name": "Eve", "code": "y > 2"})
    assert "**Ada & Bob**" in first
    assert "- [x] Ada & Bob" in first
    assert "x < 1" in first
    assert "**Eve**" in second
    assert "Ada" not in second
    assert renderer({"name": "Ada & Bob", "code": "x < 1"}) == first
