from typing import Any, cast

import pytest

import textcompose as tc
from textcompose.core.errors import ComposeError
from textcompose.nodes.inline.markup_format import MarkupFormat, TelegramHTMLFormat, TelegramMarkdownV2Format
from textcompose.targets.telegram_rich import TelegramRich


@pytest.mark.parametrize(
    ("format", "template"),
    [
        (TelegramHTMLFormat(), '<b>MARKERA123</b><a href="MARKERB234">Link</a><code>MARKERC345</code>'),
        (TelegramMarkdownV2Format(), "*MARKERA123*[Link](MARKERB234)`MARKERC345`"),
    ],
)
def test_interpolated_markup_preserves_text_url_and_code(format, template):
    values = {
        "MARKERA123": "a<b>&*`",
        "MARKERB234": 'https://example.com/a?x=1&z=")*',
        "MARKERC345": "a`*<&",
    }
    node = format.parse_interpolated(template, values)
    result = cast("dict[str, Any]", tc.render(node, target=TelegramRich))
    assert result["blocks"] == [
        {
            "type": "paragraph",
            "text": [
                {"type": "bold", "text": values["MARKERA123"]},
                {"type": "url", "text": "Link", "url": values["MARKERB234"]},
                {"type": "code", "text": values["MARKERC345"]},
            ],
        }
    ]


def test_markdown_interpolation_inside_spoiler_is_not_reparsed():
    node = TelegramMarkdownV2Format().parse_interpolated("||before MARKERA123||", {"MARKERA123": "*unsafe*||"})
    result = cast("dict[str, Any]", tc.render(node, target=TelegramRich))
    assert result["blocks"][0]["text"] == {"type": "spoiler", "text": "before *unsafe*||"}


@pytest.mark.parametrize(
    "template", ["<MARKERA123>x</MARKERA123>", '<a MARKERA123="x">link</a>', "<!-- MARKERA123 -->"]
)
def test_html_rejects_unsupported_positions(template):
    with pytest.raises(ComposeError, match="not supported"):
        TelegramHTMLFormat().parse_interpolated(template, {"MARKERA123": "x"})


def test_substitutions_do_not_recursively_expand_and_validate_markers():
    node = TelegramHTMLFormat().parse_interpolated(
        "MARKERA123 MARKERB234", {"MARKERA123": "MARKERB234", "MARKERB234": "<x>"}
    )
    assert tc.render(node) == "MARKERB234 <x>"
    with pytest.raises(ComposeError, match="ASCII"):
        TelegramHTMLFormat().parse_interpolated("x_", {"x_": "x"})


def test_user_format_must_explicitly_support_interpolation():
    class Custom(MarkupFormat):
        def parse(self, source):
            return source

    with pytest.raises(ComposeError, match="does not support interpolated"):
        Custom().parse_interpolated("MARKERA123", {"MARKERA123": "x"})


def test_time_url_interpolation_does_not_create_query_parameters():
    from textcompose import nodes as n

    view = n.TelegramMarkdownV2(n.Format("![time](tg://time?unix={timestamp})"))
    valid = cast("dict[str, Any]", tc.render(view, {"timestamp": "1"}, target=TelegramRich))
    invalid = cast("dict[str, Any]", tc.render(view, {"timestamp": "1&format=t"}, target=TelegramRich))
    assert valid["blocks"][0]["text"]["unix_time"] == 1
    assert invalid["blocks"][0]["text"] == "time"
