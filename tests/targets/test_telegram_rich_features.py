import pytest

from textcompose import D, render
from textcompose.core.errors import ComposeError
from textcompose.nodes import (
    Bold,
    Button,
    Buttons,
    Cell,
    Paragraph,
    Ref,
    Row,
    Table,
)
from textcompose.nodes import TelegramHTML as TelegramHTMLNode
from textcompose.targets import GitHubFlavoredMarkdown, Plain, TelegramHTML, TelegramMarkdownV2
from textcompose.targets.telegram_rich import ButtonOpts, TelegramRich


def test_telegram_html_time_round_trips() -> None:
    source = '<tg-time unix="1647531900" format="wDT">tomorrow</tg-time>'
    node = TelegramHTMLNode(D.html)
    assert render(node, {"html": source}, target=TelegramHTML) == source
    assert render(node, {"html": source}, target=TelegramMarkdownV2) == (
        "![tomorrow](tg://time?unix=1647531900&format=wDT)"
    )
    rich = render(node, {"html": source}, target=TelegramRich)
    assert rich["blocks"] == [
        {
            "type": "paragraph",
            "text": {"type": "date_time", "text": "tomorrow", "unix_time": 1647531900, "date_time_format": "wDT"},
        }
    ]
    assert render(TelegramHTMLNode('<tg-time unix="invalid">fallback</tg-time>'), target=Plain) == "fallback"


def test_telegram_html_time_preserves_empty_format() -> None:
    message = render(TelegramHTMLNode('<tg-time unix="123" format="">text</tg-time>'), target=TelegramRich)
    assert message["blocks"] == [
        {
            "type": "paragraph",
            "text": {"type": "date_time", "text": "text", "unix_time": 123, "date_time_format": ""},
        }
    ]
    no_format = render(TelegramHTMLNode('<tg-time unix="123">text</tg-time>'), target=TelegramRich)
    assert no_format["blocks"] == message["blocks"]


def test_telegram_html_reference_definition() -> None:
    message = render(TelegramHTMLNode('<tg-reference name="n">note</tg-reference>'), target=TelegramRich)
    assert message["blocks"] == [
        {"type": "paragraph", "text": {"type": "reference", "text": "note", "name": "n"}}
    ]


def test_same_button_in_text_and_row_with_rich_options() -> None:
    button = Button("Search", opts=TelegramRich.button(switch_inline_query_current_chat="query"))
    inline = render(Paragraph("Go ", button), target=TelegramRich)
    expected = {"text": "Search", "switch_inline_query_current_chat": "query"}
    assert inline["blocks"] == [{"type": "paragraph", "text": ["Go ", {"type": "button", "button": expected}]}]
    row = render(Buttons(button), target=TelegramRich)
    assert row["blocks"] == [{"type": "buttons", "buttons": [expected]}]


@pytest.mark.parametrize(
    "button",
    [
        Button("No action"),
        Button("Two actions", url="https://example.com") @ TelegramRich.button(callback_data="go"),
        Button("Wrong style", url="https://example.com") @ TelegramRich.button(style="link"),
        Button(Bold("Unsupported formatting"), url="https://example.com"),
    ],
)
def test_invalid_rich_button_is_rejected(button) -> None:
    with pytest.raises(ComposeError, match="Telegram Rich button"):
        render(Buttons(button), target=TelegramRich)


@pytest.mark.parametrize("target", [Plain, TelegramHTML, TelegramMarkdownV2, GitHubFlavoredMarkdown])
def test_inline_button_falls_back_to_label_or_link(target) -> None:
    assert render(Paragraph(Button("Action")), target=target) == "Action"
    assert "example.com" in render(Paragraph(Button("Link", url="https://example.com")), target=target)


@pytest.mark.parametrize(
    "opts,field",
    [
        (ButtonOpts(web_app={"url": "https://example.com"}), "web_app"),
        (ButtonOpts(login_url={"url": "https://example.com"}), "login_url"),
        (
            ButtonOpts(switch_inline_query_chosen_chat={"query": "q"}),
            "switch_inline_query_chosen_chat",
        ),
        (ButtonOpts(disabled=True), "disabled"),
    ],
)
def test_rich_button_actions(opts, field) -> None:
    message = render(Buttons(Button("Action") @ opts), target=TelegramRich)
    assert message["blocks"] and message["blocks"][0]["type"] == "buttons"
    assert message["blocks"][0]["buttons"][0][field] is not None


def test_table_style_and_cell_vertical_alignment() -> None:
    table = Table(Row(Cell("data", valign="bottom")), opts=TelegramRich.table(bordered=True))
    message = render(table, target=TelegramRich)
    assert message["blocks"] == [
        {
            "type": "table",
            "cells": [
                [
                    {
                        "text": "data",
                        "is_header": False,
                        "align": "left",
                        "valign": "bottom",
                        "colspan": 1,
                        "rowspan": 1,
                    }
                ]
            ],
            "is_bordered": True,
            "is_compact": False,
            "is_striped": False,
        }
    ]


def test_ref_options_reuse_ref_node_for_both_reference_roles() -> None:
    view = Paragraph(
        Ref("note", name="n", opts=TelegramRich.ref(kind="definition")),
        Ref("link", name="n") @ TelegramRich.ref(kind="reference"),
        Ref("anchor", name="n"),
    )
    rich = render(view, target=TelegramRich)
    assert rich["blocks"] == [
        {
            "type": "paragraph",
            "text": [
                {"type": "reference", "text": "note", "name": "n"},
                {"type": "reference_link", "text": "link", "reference_name": "n"},
                {"type": "anchor_link", "text": "anchor", "anchor_name": "n"},
            ],
        }
    ]


def test_rich_message_options_belong_to_target() -> None:
    target = TelegramRich(is_rtl=True, skip_entity_detection=True)
    result = render(Paragraph("hello"), target=target)
    assert result.get("is_rtl") is True
    assert result.get("skip_entity_detection") is True
    assert result["blocks"] == [{"type": "paragraph", "text": "hello"}]


def test_required_nodes_omit_empty_rich_content() -> None:
    from textcompose.nodes import Footer, Heading, Math

    for node in (Paragraph(D.value), Heading(D.value), Footer(D.value), Math(D.value), Ref(D.value, name="ref")):
        view = render(node, {"value": None}, target=TelegramRich)
        assert not view["blocks"]
        view = render(node, {"value": ""}, target=TelegramRich)
        assert not view["blocks"]
