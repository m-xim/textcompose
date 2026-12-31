import pytest

from textcompose import D, render
from textcompose.core.errors import ComposeError
from textcompose.nodes import EntityKind, EntityOptions, Paragraph, Text
from textcompose.targets import (
    GitHubFlavoredMarkdown,
    Plain,
    TelegramEntities,
    TelegramHTML,
    TelegramMarkdownV2,
)
from textcompose.targets.telegram_rich import TelegramRich


@pytest.mark.parametrize(
    ("kind", "type_tag", "field", "visible_text", "value"),
    [
        (EntityKind.HASHTAG, "hashtag", "hashtag", "#python", "python"),
        (EntityKind.CASHTAG, "cashtag", "cashtag", "$USD", "USD"),
        (EntityKind.BOT_COMMAND, "bot_command", "bot_command", "/start", "/start"),
        (EntityKind.MENTION, "mention", "username", "@example", "example"),
        (EntityKind.URL, "url", "url", "https://example.com", "https://example.com"),
        (EntityKind.EMAIL, "email_address", "email_address", "person@example.com", "person@example.com"),
        (EntityKind.PHONE, "phone_number", "phone_number", "+123456789", "+123456789"),
        (EntityKind.BANK_CARD, "bank_card_number", "bank_card_number", "4242424242424242", "4242424242424242"),
        (EntityKind.TON_ADDRESS, "ton_address", "address", "EQD_example", "EQD_example"),
    ],
)
def test_explicit_entity_resolves_dynamic_visible_text_and_value(kind, type_tag, field, visible_text, value) -> None:
    rich_node = Text(D.label, opts=TelegramRich.entity(kind=kind, value=D.value))
    result = render(Paragraph(rich_node), {"label": "visible", "value": value}, target=TelegramRich)
    assert result["blocks"] == [{"type": "paragraph", "text": {"type": type_tag, "text": "visible", field: value}}]

    # TelegramEntities preserves all 9 explicit entity types when visible text matches canonical value.
    ent_type = "email" if type_tag == "email_address" else type_tag
    ent_node = Text(D.label, opts=EntityOptions(kind=kind, value=D.value))
    ent_result = render(Paragraph(ent_node), {"label": visible_text, "value": value}, target=TelegramEntities)
    assert ent_result == {
        "text": visible_text,
        "entities": [{"type": ent_type, "offset": 0, "length": len(visible_text)}],
    }

    # TelegramEntities.entity(kind=...) also works without repeating `value` when text already carries it.
    inferred = render(Paragraph(Text(visible_text) @ TelegramEntities.entity(kind=kind)), target=TelegramEntities)
    assert inferred == ent_result


def test_telegram_entities_rejects_mismatched_explicit_entity_value() -> None:
    node = Text("custom label", opts=EntityOptions(kind=EntityKind.TON_ADDRESS, value="EQD_real_address"))
    with pytest.raises(ComposeError, match="cannot preserve an explicit entity value differing from its visible text"):
        render(node, target=TelegramEntities)


@pytest.mark.parametrize("target", [Plain, GitHubFlavoredMarkdown, TelegramHTML, TelegramMarkdownV2])
def test_unsupported_target_rejects_explicit_entity(target) -> None:
    node = Text("#python", opts=EntityOptions(kind=EntityKind.HASHTAG, value="python"))
    with pytest.raises(ComposeError, match="cannot preserve explicit text entities"):
        render(node, target=target)
    assert render(Text("#python"), target=target)


@pytest.mark.parametrize("target", [TelegramRich, TelegramEntities])
def test_explicit_entity_rejects_non_string_dynamic_value(target) -> None:
    node = Text("#42", opts=EntityOptions(kind=EntityKind.HASHTAG, value=D.value))
    with pytest.raises(ComposeError, match="entity value must be a string"):
        render(node, {"value": 42}, target=target)
