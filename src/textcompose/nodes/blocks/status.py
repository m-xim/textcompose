from typing import TYPE_CHECKING, Any, Final

from textcompose.core.format import Target
from textcompose.core.node import Block, Content, Inline, Lazy, Node
from textcompose.core.registry import renders
from textcompose.core.runtime.frame import Fn, Frame

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class Thinking(Node[Block]):
    """A draft-only indicator, omitted when rendering the final document."""

    def __init__(self, *content: Content[Inline], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.content: Final = content or ("Thinking…",)

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        content = compiler.compile_inline_seq(self.content)

        def draft_content(frame: Frame) -> Any:
            return content(frame) if frame.draft else None

        render = compiler.compile_renders(self, {"content": draft_content})
        return lambda frame: render(frame) if frame.draft else None

    @renders(Target)
    def render_thinking(self, content: Any, fmt: Target[Any]) -> Any:
        return fmt.wrap_auto_paragraph(content)
