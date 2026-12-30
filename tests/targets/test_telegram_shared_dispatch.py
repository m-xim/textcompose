import pytest

from textcompose import render
from textcompose.core.registry import renders
from textcompose.nodes import Item, List, Paragraph
from textcompose.targets import TelegramHTML, TelegramMarkdownV2


@pytest.mark.parametrize("target", [TelegramHTML, TelegramMarkdownV2])
def test_shared_renderer_keeps_node_and_target_override_priority(target):
    class CustomParagraph(Paragraph):
        @renders(TelegramHTML, TelegramMarkdownV2)
        def custom(self, content: str) -> str:
            return f"node:{content}"

    class CustomTarget(target):
        @renders(CustomParagraph)
        def custom(self, content: str) -> str:
            return f"target:{content}"

    assert render(CustomParagraph("text"), target=target) == "node:text"
    assert render(CustomParagraph("text"), target=CustomTarget) == "target:text"


def test_telegram_markdown_v2_supports_ordered_list_styles():
    view = List(Item("First"), Item("Second", checked=True), ordered=True, style="a")
    assert render(view, target=TelegramMarkdownV2) == "a\\. First\nb\\. \\[x\\] Second"
