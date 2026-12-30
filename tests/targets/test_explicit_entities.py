import pytest
from aiogram import types

from textcompose import D, render
from textcompose.core.errors import ComposeError
from textcompose.nodes import EntityKind, EntityOptions, Paragraph, Text
from textcompose.targets import GitHubFlavoredMarkdown, Plain, TelegramHTML, TelegramMarkdownV2
from textcompose.targets.telegram_rich import TelegramRich


@pytest.mark.parametrize(
    ("kind", "model", "field", "value"),
    [
        (EntityKind.HASHTAG, types.RichTextHashtag, "hashtag", "python"),
        (EntityKind.CASHTAG, types.RichTextCashtag, "cashtag", "USD"),
        (EntityKind.BOT_COMMAND, types.RichTextBotCommand, "bot_command", "/start"),
        (EntityKind.MENTION, types.RichTextMention, "username", "example"),
        (EntityKind.URL, types.RichTextUrl, "url", "https://example.com"),
        (EntityKind.EMAIL, types.RichTextEmailAddress, "email_address", "person@example.com"),
        (EntityKind.PHONE, types.RichTextPhoneNumber, "phone_number", "+123456789"),
        (EntityKind.BANK_CARD, types.RichTextBankCardNumber, "bank_card_number", "4242424242424242"),
        (EntityKind.TON_ADDRESS, types.RichTextTonAddress, "address", "example"),
    ],
)
def test_explicit_entity_resolves_dynamic_visible_text_and_value(kind, model, field, value) -> None:
    node = Text(D.label, opts=TelegramRich.entity(kind=kind, value=D.value))
    result = render(Paragraph(node), {"label": "visible", "value": value}, target=TelegramRich)
    assert result.blocks == [types.InputRichBlockParagraph(text=model(text="visible", **{field: value}))]


@pytest.mark.parametrize("target", [Plain, TelegramHTML, TelegramMarkdownV2, GitHubFlavoredMarkdown])
def test_unsupported_target_rejects_explicit_entity(target) -> None:
    node = Text("#python", opts=EntityOptions(kind=EntityKind.HASHTAG, value="python"))
    with pytest.raises(ComposeError, match="cannot preserve explicit text entities"):
        render(node, target=target)
    assert render(Text("#python"), target=target)


def test_explicit_entity_rejects_non_string_dynamic_value() -> None:
    node = Text("visible") @ TelegramRich.entity(kind=EntityKind.HASHTAG, value=D.value)
    with pytest.raises(ComposeError, match="entity value must be a string"):
        render(node, {"value": 42}, target=TelegramRich)
