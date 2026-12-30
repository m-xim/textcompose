"""Shared nodes remain usable across targets with different capabilities."""

import pytest
from aiogram import types

from textcompose import D, render
from textcompose.core.registry import renders
from textcompose.nodes import (
    Bold,
    Button,
    Buttons,
    Code,
    Emoji,
    Italic,
    Link,
    Math,
    Media,
    MediaAttrs,
    Mention,
    Paragraph,
)
from textcompose.nodes import TelegramHTML as TelegramHTMLNode
from textcompose.targets import GitHubFlavoredMarkdown, Plain, TelegramHTML, TelegramMarkdownV2
from textcompose.targets.telegram_rich import TelegramRich


@pytest.mark.parametrize(
    "view",
    [Bold(D.missing), Italic(D.missing), Code(D.missing), Link(D.missing, url="https://example.com"), Math(D.missing)],
)
@pytest.mark.parametrize("target", [Plain, GitHubFlavoredMarkdown, TelegramHTML, TelegramMarkdownV2])
def test_missing_inline_content_does_not_render_formatting(view, target) -> None:
    assert render(view, {}, target=target) == ""


def test_mention_and_emoji_without_platform_identifiers() -> None:
    view = Paragraph(Mention("Alice"), " ", Emoji("⭐"))
    for target in (Plain, GitHubFlavoredMarkdown, TelegramHTML, TelegramMarkdownV2):
        assert render(view, target=target) == "Alice ⭐"
    rich = render(view, target=TelegramRich)
    assert rich.blocks == [types.InputRichBlockParagraph(text="Alice ⭐")]


def test_media_detection_depends_on_target_and_explicit_kind_wins() -> None:
    view = Media(D.source)
    data = {"source": "https://example.com/sound.opus?token=1"}
    assert render(view, data, target=Plain) == "[audio: https://example.com/sound.opus?token=1]"
    rich = render(view, data, target=TelegramRich)
    assert rich.blocks and isinstance(rich.blocks[0], types.InputRichBlockVoiceNote)
    explicit = render(Media("sound.opus", kind="audio"), target=TelegramRich)
    assert explicit.blocks and isinstance(explicit.blocks[0], types.InputRichBlockAudio)


def test_unused_media_attributes_are_not_evaluated() -> None:
    def fail() -> str:
        raise AssertionError("Plain does not use media attribution")

    view = Media("photo.jpg").with_(MediaAttrs(credit=fail))
    assert render(view, target=Plain) == "[photo: photo.jpg]"


def test_telegram_rich_subclass_can_override_grouped_handlers() -> None:
    class CustomRich(TelegramRich):
        @renders(Bold)
        def custom_bold(self, content: str) -> str:
            return f"[{content}]"

    result = render(Paragraph(Bold("hello")), target=CustomRich)
    assert result.blocks == [types.InputRichBlockParagraph(text="[hello]")]


def test_telegram_html_input_is_converted_to_shared_nodes() -> None:
    view = TelegramHTMLNode('<a href="tg://user?id=123">Alice</a> <tg-emoji emoji-id="321">⭐</tg-emoji>')
    assert render(view, target=Plain) == "Alice ⭐"
    assert render(view, target=TelegramHTML) == (
        '<a href="tg://user?id=123">Alice</a> <tg-emoji emoji-id="321">⭐</tg-emoji>'
    )


def test_telegram_button_row_limit_belongs_to_target() -> None:
    view = Buttons(*(Button(str(i), url="https://example.com") for i in range(9)))
    assert view.per_row is None
    rich = render(view, target=TelegramRich)
    assert rich.blocks and [
        len(block.buttons) for block in rich.blocks if isinstance(block, types.InputRichBlockButtons)
    ] == [8, 1]
