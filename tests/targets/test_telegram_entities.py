import pytest

pytest.importorskip("aiogram")

from aiogram.methods import SendMessage
from aiogram.types import MessageEntity
from aiogram.utils.text_decorations import html_decoration

import textcompose as tc
from textcompose import nodes as n
from textcompose.integrations.aiogram import to_aiogram_entities
from textcompose.targets import TelegramEntities, TelegramHTML, TelegramMarkdownV2


def test_telegram_entities_utf16_offsets_and_aiogram_unparse_parity() -> None:
    view = n.Doc(
        n.Heading("Отчёт 🚀 ", tc.D.title),
        n.Paragraph(
            "Привет, ",
            n.Bold("пользователь ", n.Italic(tc.D.name)),
            "! ",
            n.Emoji("⭐", identifier="54321"),
            " ",
            n.Link("открыть", url="https://example.com/?a=1&b=2"),
            " ",
            n.Mention("Ada", identifier=42),
            " ",
            n.Code("x < y & z > 0"),
        ),
        n.Quote(n.Paragraph("Цитата ", n.Spoiler("секрет")), credit="Автор", expandable=True),
        n.CodeBlock("def run():\n    return 1 < 2", lang="python"),
    )
    data = {"title": "2026", "name": "<Ада> 🧭"}

    payload = tc.render(view, data, target=TelegramEntities)
    assert tc.render(view, data, target="telegram_entities") == payload
    assert tc.render(view, data, target="entities") == payload

    fast_kwargs = to_aiogram_entities(payload)
    validated_kwargs = to_aiogram_entities(payload, validate=True)

    assert fast_kwargs["text"] == validated_kwargs["text"] == payload["text"]
    assert all(isinstance(e, MessageEntity) for e in validated_kwargs["entities"])

    # Verify SendMessage wire serialization matches between fast and validated modes.
    msg_fast = SendMessage(chat_id=1, **fast_kwargs).model_dump(exclude_none=True, warnings=False)
    msg_val = SendMessage(chat_id=1, **validated_kwargs).model_dump(exclude_none=True, warnings=False)
    assert msg_fast == msg_val

    # Verify aiogram's own UTF-16 unparser reconstructs exact HTML matching TelegramHTML!
    unparsed_html = html_decoration.unparse(validated_kwargs["text"], validated_kwargs["entities"])
    rendered_html = tc.render(view, data, target=TelegramHTML)
    assert unparsed_html == rendered_html


def test_telegram_entities_empty_and_multiline_lists() -> None:
    assert tc.render(n.Paragraph(tc.D.missing), {}, target=TelegramEntities) == {"text": "", "entities": []}

    view = n.List(
        n.Item(n.Paragraph(n.Bold("First\nline")), checked=True),
        n.Item(n.Paragraph(n.Italic("Second"))),
        ordered=True,
    )
    payload = tc.render(view, target=TelegramEntities)
    validated = to_aiogram_entities(payload, validate=True)
    assert html_decoration.unparse(validated["text"], validated["entities"]) == tc.render(view, target=TelegramHTML)


def test_telegram_all_blocks_and_inline_elements_parity_across_three_targets() -> None:
    view = n.Doc(
        n.Section(
            n.Paragraph(
                n.Underline("u"),
                " ",
                n.Strike("s"),
                " ",
                n.Sub("sub"),
                n.Sup("sup"),
                " ",
                n.Mention("@alice", identifier="@alice"),
                " ",
                n.Link("jump", url="#sec"),
                " ",
                n.Time(1_700_000_000, fmt="t", text="12:00"),
                " ",
                n.Math("a+b"),
            ),
            title="Closed",
            open=False,
        ),
        n.Anchor("sec"),
        n.PullQuote("Quote", credit="Author"),
        n.Table(("Ada", "42"), headers=("Name", "Score"), caption="Results"),
        n.Gallery(n.Media("https://example.com/a.jpg", caption="Pic"), caption="Album"),
        n.Map((55.75, 37.61), zoom=12),
        n.Buttons(n.Button("Site", url="https://example.com"), n.Button("Plain")),
        n.Footer("End"),
    )

    ent_payload = tc.render(view, target=TelegramEntities)
    html_out = tc.render(view, target=TelegramHTML)
    md_out = tc.render(view, target=TelegramMarkdownV2)

    validated = to_aiogram_entities(ent_payload, validate=True)
    assert html_decoration.unparse(validated["text"], validated["entities"]) == html_out
    assert md_out
