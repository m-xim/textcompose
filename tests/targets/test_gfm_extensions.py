from html_to_markdown import ConversionOptions

from textcompose.targets._internal import markdown
from textcompose.targets._internal.markdown import convert_to_gfm


def test_details_visitor_preserves_nested_content_and_literal_marker() -> None:
    source = (
        "<details open><summary>Outer</summary><p>TEXTCOMPOSEDETAIL0END</p>"
        "<details><summary>Inner</summary><strong>bold</strong></details></details>"
    )
    result = convert_to_gfm(source, ConversionOptions(preserve_tags=["summary"]))
    assert result == (
        "<details open>\n<summary>Outer</summary>\n\nTEXTCOMPOSEDETAIL0END\n\n"
        "<details>\n<summary>Inner</summary>\n\n**bold**\n</details>\n</details>"
    )


def test_table_alignment_in_nested_details() -> None:
    source = (
        "<details><summary>Scores</summary><TABLE><tr>"
        '<th style="text-align: left">Name</th><th align="right">Score</th></tr>'
        "<tr><td>Ada</td><td>12</td></tr></TABLE></details>"
    )
    result = convert_to_gfm(source, ConversionOptions(preserve_tags=["summary"]))
    assert "<details>" in result
    assert "| :--- | ----: |" in result
    assert "| Ada  | 12    |" in result
    assert result.endswith("</details>")


def test_conversion_without_tables_skips_extra_html_parse(monkeypatch) -> None:
    def unexpected_parse(*args, **kwargs):
        raise AssertionError("Only table alignment needs the extra HTML parse")

    monkeypatch.setattr(markdown, "fragment_fromstring", unexpected_parse)
    assert convert_to_gfm("<p>Hello <strong>Ada</strong></p>", ConversionOptions()) == "Hello **Ada**"


def test_table_is_emitted_once_with_alignment():
    import textcompose as tc
    from textcompose.nodes import Table
    from textcompose.targets import GitHubFlavoredMarkdown

    view = Table(("Ada", "12"), headers=("Name", "Score"), align=("left", "right"))
    assert tc.render(view, target=GitHubFlavoredMarkdown) == ("| Name | Score |\n| :--- | ----: |\n| Ada  | 12    |")


def test_headerless_table_keeps_first_row_as_data():
    import textcompose as tc
    from textcompose.nodes import Table
    from textcompose.targets import GitHubFlavoredMarkdown

    view = Table(("Ada", "12"), ("Bob", "13"), align=("left", "right"))
    result = tc.render(view, target=GitHubFlavoredMarkdown)
    lines = result.splitlines()
    assert len(lines) == 4
    assert "Ada" not in lines[0]
    assert ":" in lines[1]
    assert "Ada" in lines[2]
    assert "Bob" in lines[3]


def test_two_tables_are_emitted_once():
    source = (
        '<table><tr><th align="left">A</th></tr><tr><td>first</td></tr></table>'
        '<table><tr><th align="right">B</th></tr><tr><td>second</td></tr></table>'
    )
    result = convert_to_gfm(source, ConversionOptions())
    assert result.count("first") == result.count("second") == 1
    assert "| :---- |" in result
    assert "| -----: |" in result
    assert "TEXTCOMPOSETABLE" not in result


def test_table_alignment_in_quote_and_list():
    table = '<table><tr><th align="right">Header</th></tr><tr><td>value</td></tr></table>'
    for source in (f"<blockquote>{table}</blockquote>", f"<ul><li>{table}</li></ul>"):
        result = convert_to_gfm(source, ConversionOptions())
        assert result.count("value") == 1
        assert "| -----: |" in result
        assert "TEXTCOMPOSETABLE" not in result


def test_literal_markdown_markers_do_not_change_bold_semantics():
    from markdown_it import MarkdownIt

    import textcompose as tc
    from textcompose.nodes import Bold, Paragraph
    from textcompose.targets import GitHubFlavoredMarkdown

    parser = MarkdownIt("commonmark")
    for value in ("<tag> & *", "*word*", "_word_", "a **"):
        for view, data in (
            (Paragraph(Bold(value)), {}),
            (Paragraph(Bold(tc.D.value)), {"value": value}),
        ):
            output = tc.render(view, data, target=GitHubFlavoredMarkdown)
            html = parser.render(output)
            assert html.startswith("<p><strong>")
            assert html.endswith("</strong></p>\n")
            assert "TEXTCOMPOSETABLE" not in output


def test_math_preserves_literal_latex_for_static_and_dynamic_content():
    import textcompose as tc
    from textcompose.core.node import Block
    from textcompose.nodes import Doc, Math, Paragraph
    from textcompose.targets import GitHubFlavoredMarkdown

    value = r"x < y &amp; z + \alpha"
    for expr, data in ((value, {}), (tc.D.value, {"value": value})):
        assert tc.render(Paragraph(Math(expr)), data, target=GitHubFlavoredMarkdown) == f"${value}$"
        view = Doc(Paragraph("before"), Math[Block](expr), Paragraph("after"))
        assert tc.render(view, data, target=GitHubFlavoredMarkdown) == f"before\n\n$$\n{value}\n$$\n\nafter"


def test_anchor_and_reference_use_github_compatible_html():
    import textcompose as tc
    from textcompose.nodes import Anchor, Doc, Paragraph, Ref
    from textcompose.targets import GitHubFlavoredMarkdown

    view = Doc(Anchor(tc.D.name), Paragraph(Ref("jump", name=tc.D.name)))
    assert tc.render(view, {"name": "section"}, target=GitHubFlavoredMarkdown) == (
        '<a name="section"></a>\n\n[jump](#section)'
    )


def test_media_and_code_preserve_literal_entities_and_formatted_captions():
    from markdown_it import MarkdownIt

    import textcompose as tc
    from textcompose.nodes import Bold, CodeBlock, Doc, Media
    from textcompose.targets import GitHubFlavoredMarkdown

    view = Doc(
        Media(tc.D.url, caption=Bold(tc.D.caption)),
        CodeBlock(tc.D.code, lang="text"),
    )
    data = {"url": "https://example.com/image.png?q=&amp;", "caption": "A & B", "code": "x &amp; y < z"}
    result = tc.render(view, data, target=GitHubFlavoredMarkdown)
    html = MarkdownIt("commonmark").render(result)
    assert 'alt="A &amp; B"' in html
    assert 'src="https://example.com/image.png?q=&amp;amp;"' in html
    assert "x &amp;amp; y &lt; z" in html


def test_gfm_attributes_are_passed_raw_to_lxml(monkeypatch):
    import textcompose as tc
    from textcompose.nodes import Link, Paragraph
    from textcompose.targets import GitHubFlavoredMarkdown, html
    from textcompose.targets._internal.gfm_fragment import element

    def unexpected_escape(*args, **kwargs):
        raise AssertionError("GFM attributes must be escaped only by lxml serialization")

    monkeypatch.setattr(html, "escape_attribute", unexpected_escape)
    value = 'a&b <c> "d" &amp;'
    assert element("a", attrs={"href": value}).get("href") == value
    view = Paragraph(Link("go", url=tc.D.url))
    result = tc.render(view, {"url": "https://example.com/?a=1&b=2"}, target=GitHubFlavoredMarkdown)
    assert result == "[go](https://example.com/?a=1&b=2)"
