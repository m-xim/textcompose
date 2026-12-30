from collections.abc import Iterable
from typing import TYPE_CHECKING, Final

from textcompose.core.errors import ComposeError
from textcompose.core.node import Inline, Lazy, Node
from textcompose.core.runtime.frame import Fn, Frame
from textcompose.nodes.inline._internal.string_source import (
    InterpolatedString,
    StringSource,
    collect_markup_parts,
)
from textcompose.nodes.inline.markup_format import (
    MarkdownFormat,
    MarkupFormat,
    MarkupPart,
    TelegramHTMLFormat,
    TelegramMarkdownV2Format,
)

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler

type MarkupSource = Lazy[str | Iterable[MarkupPart]] | StringSource


def _parse_markup_value(value: object, format: MarkupFormat, name: str) -> Node[Inline] | None:
    if isinstance(value, str):
        return format.parse(value) if value else None
    if isinstance(value, InterpolatedString):
        return format.parse_interpolated(value.text, value.values) if value.text else None
    if isinstance(value, Iterable) and not isinstance(value, (bytes, bytearray)):
        collected = collect_markup_parts(value, error_prefix=f"{name}(...)")
        return format.parse_interpolated(collected.text, collected.values) if collected is not None else None
    raise ComposeError(f"{name}(...) expected str or markup parts, got {type(value).__name__}")


def compile_markup(compiler: Compiler, source: MarkupSource, format: MarkupFormat, name: str) -> Fn:
    def parse_source(value: object) -> Node[Inline] | None:
        return _parse_markup_value(value, format, name)

    if isinstance(source, StringSource):
        source_fn = source.compile_string(compiler)

        def render_source(frame: Frame):
            value = source_fn(frame)
            if value is None:
                return None
            node = _parse_markup_value(value, format, name)
            return compiler.render_live_node(node, frame, expected_kind=Inline) if node is not None else None

        return render_source
    return compiler.map(parse_source, source)


class Markup(Node[Inline]):
    """Parse inline markup using a user-supplied input format."""

    def __init__(self, source: MarkupSource, *, format: MarkupFormat, when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.source: Final = source
        self.format: Final = format
        self._parsed: Final = format.parse(source) if isinstance(source, str) else None

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if self._parsed is not None:
            return compiler.compile_child(self._parsed, expected_kind=Inline)
        return compile_markup(compiler, self.source, self.format, "Markup")


_TELEGRAM_HTML_FORMAT: Final = TelegramHTMLFormat()
_MARKDOWN_FORMAT: Final = MarkdownFormat()
_TELEGRAM_MARKDOWN_V2_FORMAT: Final = TelegramMarkdownV2Format()


class TelegramHTML(Markup):
    """Parse Telegram HTML inline markup into TextCompose nodes."""

    def __init__(self, source: MarkupSource, *, when: Lazy[bool] | None = None) -> None:
        super().__init__(source, format=_TELEGRAM_HTML_FORMAT, when=when)


class Md(Markup):
    """Parse inline Markdown into TextCompose nodes."""

    def __init__(self, source: MarkupSource, *, when: Lazy[bool] | None = None) -> None:
        super().__init__(source, format=_MARKDOWN_FORMAT, when=when)


class TelegramMarkdownV2(Markup):
    """Parse Telegram MarkdownV2 inline markup into TextCompose nodes."""

    def __init__(self, source: MarkupSource, *, when: Lazy[bool] | None = None) -> None:
        super().__init__(source, format=_TELEGRAM_MARKDOWN_V2_FORMAT, when=when)
