"""Internal contract for nodes that produce markup source strings."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from string import Formatter
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from textcompose.core.runtime.frame import Fn

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


@dataclass(slots=True)
class InterpolatedString:
    """Markup text with opaque placeholders for literal interpolated values."""

    text: str = ""
    values: dict[str, str] = field(default_factory=dict)
    _nonce: str = field(default_factory=lambda: uuid4().hex)

    def add(self, value: str) -> str:
        token = f"TCVALUE{self._nonce}X{len(self.values)}END"
        self.values[token] = value
        return token


def format_interpolated(template: str, values: Mapping[str, Any]) -> InterpolatedString:
    """Apply Python formatting while recording each rendered field separately."""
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
