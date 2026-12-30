from collections.abc import Callable
from typing import TYPE_CHECKING, Final

from textcompose.core.errors import ComposeError
from textcompose.core.node import Inline, Lazy, Node
from textcompose.core.runtime.frame import Fn
from textcompose.nodes.inline._internal import parsing

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


def compile_markup(compiler: Compiler, source: Lazy[str], parse: Callable[[str], Node[Inline]], name: str) -> Fn:
    def parse_source(value: object) -> Node[Inline] | None:
        if not isinstance(value, str):
            raise ComposeError(f"{name}(...) expected str, got {type(value).__name__}")
        if not value:
            return None
        return parse(value)

    return compiler.map(parse_source, source)


class TelegramHTML(Node[Inline]):
    """Parse Telegram HTML inline markup into TextCompose nodes."""

    def __init__(self, source: Lazy[str], *, when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.source: Final = source
        self._parsed: Final = parsing.parse_telegram_html(source) if isinstance(source, str) else None

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if self._parsed is not None:
            return compiler.compile_child(self._parsed, expected_kind=Inline)
        return compile_markup(compiler, self.source, parsing.parse_telegram_html, "TelegramHTML")


class Md(Node[Inline]):
    """Parse inline Markdown into TextCompose nodes."""

    def __init__(self, source: Lazy[str], *, when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.source: Final = source
        self._parsed: Final = parsing.parse_inline_md(source) if isinstance(source, str) else None

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if self._parsed is not None:
            return compiler.compile_child(self._parsed, expected_kind=Inline)
        return compile_markup(compiler, self.source, parsing.parse_inline_md, "Md")


class TelegramMarkdownV2(Node[Inline]):
    """Parse Telegram MarkdownV2 inline markup into TextCompose nodes."""

    def __init__(self, source: Lazy[str], *, when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.source: Final = source
        self._parsed: Final = parsing.parse_telegram_markdown_v2(source) if isinstance(source, str) else None

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if self._parsed is not None:
            return compiler.compile_child(self._parsed, expected_kind=Inline)
        return compile_markup(compiler, self.source, parsing.parse_telegram_markdown_v2, "TelegramMarkdownV2")
