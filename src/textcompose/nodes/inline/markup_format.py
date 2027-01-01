from abc import ABC, abstractmethod

from textcompose.core.errors import ComposeError
from textcompose.core.node import Inline, Node
from textcompose.nodes.inline._internal import parsing

type MarkupPart = str | tuple[str, bool]


class MarkupFormat(ABC):
    """Define how an input syntax parses markup and literal interpolations."""

    @abstractmethod
    def parse(self, source: str) -> Node[Inline]: ...

    def parse_interpolated(self, source: str, values: dict[str, str]) -> Node[Inline]:
        """Parse source with opaque placeholders, preserving their literal values."""
        if values:
            raise ComposeError(f"{type(self).__name__} does not support interpolated markup")
        return self.parse(source)


class TelegramHTMLFormat(MarkupFormat):
    def parse(self, source: str) -> Node[Inline]:
        return parsing.parse_telegram_html(source)

    def parse_interpolated(self, source: str, values: dict[str, str]) -> Node[Inline]:
        return parsing.parse_telegram_html(source, interpolations=values)


class MarkdownFormat(MarkupFormat):
    def parse(self, source: str) -> Node[Inline]:
        return parsing.parse_inline_md(source)

    def parse_interpolated(self, source: str, values: dict[str, str]) -> Node[Inline]:
        return parsing.parse_inline_md(source, interpolations=values)


class TelegramMarkdownV2Format(MarkdownFormat):
    def parse(self, source: str) -> Node[Inline]:
        return parsing.parse_telegram_markdown_v2(source)

    def parse_interpolated(self, source: str, values: dict[str, str]) -> Node[Inline]:
        return parsing.parse_telegram_markdown_v2(source, interpolations=values)
