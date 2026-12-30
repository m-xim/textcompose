from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from string import Formatter
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from textcompose.core.errors import ComposeError
from textcompose.core.runtime.frame import Fn
from textcompose.nodes.inline.markup_format import MarkupPart

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


@dataclass(slots=True)
class InterpolatedString:
    text: str = ""
    values: dict[str, str] = field(default_factory=dict)
    _nonce: str = field(default_factory=lambda: uuid4().hex)

    def add(self, value: str) -> str:
        token = f"TCVALUE{self._nonce}X{len(self.values)}END"
        self.values[token] = value
        return token


def split_interpolated(result: InterpolatedString) -> Iterable[MarkupPart]:
    if not result.values:
        return (result.text,) if result.text else ()
    import re

    pattern = re.compile("|".join(re.escape(token) for token in result.values))
    pieces: list[MarkupPart] = []
    position = 0
    for match in pattern.finditer(result.text):
        if match.start() > position:
            pieces.append(result.text[position : match.start()])
        pieces.append((result.values[match.group()], False))
        position = match.end()
    if position < len(result.text):
        pieces.append(result.text[position:])
    return pieces


def collect_markup_parts(
    parts: Iterable[MarkupPart], *, error_prefix: str = "Markup parts"
) -> InterpolatedString | None:
    result = InterpolatedString()
    fragments: list[str] = []
    for part in parts:
        if isinstance(part, tuple) and len(part) == 2:
            text, is_markup = part
            if not isinstance(text, str) or not isinstance(is_markup, bool):
                raise ComposeError(f"{error_prefix} tuple must be (str, bool)")
            fragments.append(text if is_markup else result.add(text))
        elif isinstance(part, str):
            fragments.append(part)
        else:
            raise ComposeError(f"{error_prefix} must yield strings or (str, bool)")
    result.text = "".join(fragments)
    return result if result.text else None


def format_interpolated(template: str, values: Mapping[str, Any]) -> InterpolatedString:
    result = InterpolatedString()

    class MarkerFormatter(Formatter):
        depth = 0

        def get_value(self, key: Any, args: Any, kwargs: Any) -> Any:
            if isinstance(key, int):
                raise ValueError("Format string contains positional fields")  # noqa: TRY004
            return super().get_value(key, args, kwargs)

        def _vformat(self, *args: Any, **kwargs: Any) -> Any:
            self.depth += 1
            try:
                return super()._vformat(*args, **kwargs)
            finally:
                self.depth -= 1

        def format_field(self, value: Any, format_spec: str) -> str:
            formatted = super().format_field(value, format_spec)
            return result.add(formatted) if self.depth == 1 else formatted

    result.text = MarkerFormatter().vformat(template, (), values)
    return result


class StringSource(ABC):
    @abstractmethod
    def compile_string(self, compiler: Compiler) -> Fn:
        """Compile an unrendered string and preserve its interpolation boundaries."""
