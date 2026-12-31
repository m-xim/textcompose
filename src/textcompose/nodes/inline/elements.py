from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Annotated, Any, Final, Literal, Self

from textcompose.core.errors import ComposeError
from textcompose.core.format import Target
from textcompose.core.node import Content, Inline, Kind, Lazy, Node, NodeOpts, Option
from textcompose.core.registry import renders
from textcompose.core.require import Require
from textcompose.core.runtime.frame import Fn, Frame

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class Text(Node[Inline]):
    """Plain inline concatenation node."""

    def __init__(
        self,
        *content: Content[Inline],
        when: Lazy[bool] | None = None,
        opts: NodeOpts[Self] = None,
    ) -> None:
        super().__init__(when=when, opts=opts)
        self.content: Final = content

    @renders(Target)
    def render_content(self, content: Any, opts: EntityOptions | None = None) -> Any:
        if opts is not None:
            raise ComposeError("This target cannot preserve explicit text entities")
        return content


class EntityKind(Enum):
    HASHTAG = "hashtag"
    CASHTAG = "cashtag"
    BOT_COMMAND = "bot_command"
    MENTION = "mention"
    URL = "url"
    EMAIL = "email"
    PHONE = "phone"
    BANK_CARD = "bank_card"
    TON_ADDRESS = "ton_address"


@dataclass(frozen=True, slots=True)
class EntityOptions[V = Lazy[str]](Option[Text]):
    """Explicit entity type and value, independent of its displayed text."""

    kind: EntityKind
    value: V

    def compile_option(self, compiler: Compiler, *, allow_none: bool = False) -> Fn:
        if allow_none and self.value is None:
            return compiler.fmt.resolve_object(EntityOptions(kind=self.kind, value=None))
        value = compiler.compile_raw(self.value)

        def resolve(frame: Frame) -> EntityOptions[str]:
            resolved = value(frame)
            if not isinstance(resolved, str):
                raise ComposeError("Explicit entity value must be a string")
            return EntityOptions(kind=self.kind, value=resolved)

        return compiler.fold(resolve, value)


class Bold(Node[Inline]):
    def __init__(self, *content: Annotated[Content[Inline], Require()], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.content: Final = content


class Italic(Node[Inline]):
    def __init__(self, *content: Annotated[Content[Inline], Require()], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.content: Final = content


class Underline(Node[Inline]):
    def __init__(self, *content: Annotated[Content[Inline], Require()], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.content: Final = content


class Strike(Node[Inline]):
    def __init__(self, *content: Annotated[Content[Inline], Require()], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.content: Final = content


class Spoiler(Node[Inline]):
    def __init__(self, *content: Annotated[Content[Inline], Require()], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.content: Final = content


class Mark(Node[Inline]):
    """Highlighted text (`<mark>` / `RichTextMarked`)."""

    def __init__(self, *content: Annotated[Content[Inline], Require()], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.content: Final = content


class Sub(Node[Inline]):
    """Subscript inline style."""

    def __init__(self, *content: Annotated[Content[Inline], Require()], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.content: Final = content


class Sup(Node[Inline]):
    """Superscript inline style."""

    def __init__(self, *content: Annotated[Content[Inline], Require()], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.content: Final = content


class Code(Node[Inline]):
    """Monospace inline code span."""

    def __init__(self, *content: Annotated[Content[Inline], Require()], when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.content: Final = content


class Link(Node[Inline]):
    """Hyperlink recognizing `https://`, `mailto:`, `tel:`, and `#anchor` URLs."""

    def __init__(
        self,
        *content: Annotated[Content[Inline], Require()],
        url: Lazy[str],
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.content: Final = content
        self.url: Final = url


class Mention(Node[Inline]):
    """A user mention with an optional target-specific identifier."""

    def __init__(
        self,
        *content: Annotated[Content[Inline], Require()],
        identifier: Lazy[int | str | None] = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.content: Final = content
        self.identifier: Final = identifier


class Emoji(Node[Inline]):
    """An emoji with visible fallback and an optional target-specific identifier."""

    def __init__(
        self,
        fallback: Annotated[Content[Inline], Require()],
        *,
        identifier: Lazy[str | None] = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.fallback: Final = fallback
        self.identifier: Final = identifier


class Time(Node[Inline]):
    """Localized timestamp / date inline element."""

    def __init__(
        self,
        dt: Lazy[datetime | int],
        *,
        fmt: Lazy[str | None] = None,
        text: Content[Inline] = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.dt: Final = dt
        self.fmt: Final = fmt
        self.text: Final = text


class Ref(Node[Inline]):
    """Internal reference to an `Anchor(name)` within the document."""

    def __init__(
        self,
        *content: Annotated[Content[Inline], Require()],
        name: Lazy[str],
        when: Lazy[bool] | None = None,
        opts: NodeOpts[Self] = None,
    ) -> None:
        super().__init__(when=when, opts=opts)
        self.content: Final = content
        self.name: Final = name


@dataclass(frozen=True, slots=True)
class ReferenceOptions(Option[Ref]):
    """Select an anchor link, reference definition, or reference link."""

    kind: Literal["anchor", "definition", "reference"] = "anchor"


class Math[K: Kind = Inline](Node[K], dual_kind=True):
    """LaTeX mathematical expression (`Inline` by default; `Math[Block](...)` for display math)."""

    def __init__(
        self,
        latex: Annotated[Content[Inline], Require()],
        *,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.latex: Final = latex
