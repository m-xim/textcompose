from typing import TYPE_CHECKING, Final

from textcompose.core.errors import ComposeError
from textcompose.core.node import Inline, Lazy, Node
from textcompose.core.runtime.frame import Fn, Frame
from textcompose.nodes.inline._internal import parsing
from textcompose.nodes.inline._internal.string_source import InterpolatedString, StringSource
from textcompose.nodes.inline.markup_format import (
    MarkdownFormat,
    MarkupFormat,
    TelegramHTMLFormat,
    TelegramMarkdownV2Format,
)

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


def compile_markup(compiler: Compiler, source: Lazy[str] | StringSource, format: MarkupFormat, name: str) -> Fn:
    def parse_source(value: object) -> Node[Inline] | None:
        if not isinstance(value, str):
            raise ComposeError(f"{name}(...) expected str, got {type(value).__name__}")
        if not value:
            return None
        return format.parse(value)

    if isinstance(source, StringSource):
        source_fn = source.compile_string(compiler)

        def render_source(frame: Frame):
            value = source_fn(frame)
            if value is None:
                return None
            if isinstance(value, InterpolatedString):
                node = format.parse_interpolated(value.text, value.values) if value.text else None
            else:
                node = parse_source(value)
            return compiler.render_live_node(node, frame, expected_kind=Inline) if node is not None else None

        return render_source
    return compiler.map(parse_source, source)


class Markup(Node[Inline]):
    """Parse inline markup using a user-supplied input format."""

    def __init__(
        self, source: Lazy[str] | StringSource, *, format: MarkupFormat, when: Lazy[bool] | None = None
    ) -> None:
        super().__init__(when=when)
        self.source: Final = source
        self.format: Final = format
        self._parsed: Final = format.parse(source) if isinstance(source, str) else None

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if self._parsed is not None:
            return compiler.compile_child(self._parsed, expected_kind=Inline)
        return compile_markup(compiler, self.source, self.format, "Markup")


class TelegramHTML(Node[Inline]):
    """Parse Telegram HTML inline markup into TextCompose nodes."""

    def __init__(self, source: Lazy[str] | StringSource, *, when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.source: Final = source
        self._parsed: Final = parsing.parse_telegram_html(source) if isinstance(source, str) else None

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if self._parsed is not None:
            return compiler.compile_child(self._parsed, expected_kind=Inline)
        return compile_markup(compiler, self.source, TelegramHTMLFormat(), "TelegramHTML")


class Md(Node[Inline]):
    """Parse inline Markdown into TextCompose nodes."""

    def __init__(self, source: Lazy[str] | StringSource, *, when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.source: Final = source
        self._parsed: Final = parsing.parse_inline_md(source) if isinstance(source, str) else None

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if self._parsed is not None:
            return compiler.compile_child(self._parsed, expected_kind=Inline)
        return compile_markup(compiler, self.source, MarkdownFormat(), "Md")


class TelegramMarkdownV2(Node[Inline]):
    """Parse Telegram MarkdownV2 inline markup into TextCompose nodes."""

    def __init__(self, source: Lazy[str] | StringSource, *, when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.source: Final = source
        self._parsed: Final = parsing.parse_telegram_markdown_v2(source) if isinstance(source, str) else None

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if self._parsed is not None:
            return compiler.compile_child(self._parsed, expected_kind=Inline)
        return compile_markup(compiler, self.source, TelegramMarkdownV2Format(), "TelegramMarkdownV2")
