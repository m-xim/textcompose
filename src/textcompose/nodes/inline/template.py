from typing import TYPE_CHECKING, Final

from textcompose.core.node import Inline, Lazy, Node
from textcompose.core.runtime.frame import Fn

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class Format(Node[Inline]):
    """Format a template using the current render data as a mapping."""

    def __init__(self, template: str, *, when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.template: Final = template

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        template = self.template
        return compiler.bind_text_formatter(
            lambda frame: template.format_map(frame.data), expected_kind=Inline, apply_rules=False
        )
