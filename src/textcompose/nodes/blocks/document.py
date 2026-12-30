from functools import partial
from typing import TYPE_CHECKING, Annotated, Any, Final, Self

from textcompose.core.errors import ComposeError
from textcompose.core.format import Target
from textcompose.core.node import (
    Block,
    BlockContent,
    Container,
    Content,
    Inline,
    Kind,
    Lazy,
    Node,
    NodeOpts,
    clone_node,
)
from textcompose.core.registry import renders
from textcompose.core.require import Require
from textcompose.core.runtime.block_stream import DividerMark, FooterMark
from textcompose.core.runtime.frame import NONE_CONST, Const, Fn, Frame
from textcompose.nodes.inline import Bold

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class Doc(Container[Block, Block | Inline]):
    """Top-level document container independent of the output target."""

    def __init__(
        self,
        *children: BlockContent,
        when: Lazy[bool] | None = None,
        opts: NodeOpts[Self] = None,
    ) -> None:
        super().__init__(when=when, opts=opts)
        self.children: Final = children


class Section[K: Kind = Block](Container[K, Block | Inline], dual_kind=True):
    """Semantic section (`open=None` -> heading + blocks; `open=bool` -> collapsible details).

    - Empty body suppresses the entire section including `title`.
    - Dual syntax:
      - `Section("Geo", open=False)[a, b]` -> `"Geo"` becomes `title`, `[a, b]` become `children`.
      - `Section(a, b, title="Geo")` -> positional args are `children`.
      - Passing children in both `()` and `[]` (e.g. `Section(a, b)[c]`) raises `TypeError`.
    """

    def __init__(
        self,
        *children: Annotated[BlockContent, Require()],
        title: Content[Inline] = None,
        open: Lazy[bool | None] = None,
        level: Lazy[int] = 2,
        when: Lazy[bool] | None = None,
        opts: NodeOpts[Self] = None,
    ) -> None:
        super().__init__(when=when, opts=opts)
        self.children: Final = children
        self.title: Final = title
        self.open: Final = open
        self.level: Final = level

    def __getitem__(self, items: BlockContent | tuple[BlockContent, ...]) -> Self:
        body = items if isinstance(items, tuple) else (items,)
        if self.title is None and len(self.children) == 1:
            candidate = self.children[0]
            if not isinstance(candidate, Node) or candidate.effective_kind is not Block:
                return clone_node(self, title=candidate, children=body)
        if self.children:
            raise TypeError("Section: cannot pass children in both (...) and [...]")
        return clone_node(self, children=body)

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if required_slots is None:
            raise ComposeError("Section.compile requires evaluated required_slots")
        is_inline = self.effective_kind is Inline or compiler.inline_mode
        sub_c = compiler.with_context(inline_mode=True) if is_inline else compiler

        body_fn = required_slots["children"]

        if is_inline:
            if self.title is None:
                return body_fn
            bold_title_fn = sub_c.compile_node(Bold(self.title))
            sep = sub_c.fmt.escape("\n")
            join_inline = sub_c.fmt.join_inline

            def sec_inline(frame: Frame) -> Any:
                body = body_fn(frame)
                btitle = bold_title_fn(frame)
                if btitle is not None:
                    return join_inline([btitle, body], sep)
                return body

            return compiler.fold(sec_inline, body_fn, bold_title_fn)

        title_fn = sub_c.compile_child(self.title, expected_kind=Inline) if self.title is not None else NONE_CONST
        open_fn = sub_c.compile_param(self.open) if self.open is not None else NONE_CONST
        level_raw_fn = sub_c.compile_param(self.level)
        level_fn = compiler.transform(level_raw_fn, lambda value: value if isinstance(value, int) else 2)

        return compiler.compile_renders(
            self,
            {"children": body_fn, "title": title_fn, "open": open_fn, "level": level_fn},
        )


class Paragraph(Node[Block]):
    """Standard rich-text paragraph."""

    def __init__(
        self,
        *content: Annotated[Content[Inline], Require()],
        when: Lazy[bool] | None = None,
        opts: NodeOpts[Self] = None,
    ) -> None:
        super().__init__(when=when, opts=opts)
        self.content: Final = content


class Heading(Node[Block]):
    """Section heading (`level` 1..6)."""

    def __init__(
        self,
        *content: Annotated[Content[Inline], Require()],
        level: Lazy[int] = 1,
        when: Lazy[bool] | None = None,
        opts: NodeOpts[Self] = None,
    ) -> None:
        super().__init__(when=when, opts=opts)
        self.content: Final = content
        self.level: Final = level


def H1(*content: Content[Inline], when: Lazy[bool] | None = None) -> Heading:
    return Heading(*content, level=1, when=when)


def H2(*content: Content[Inline], when: Lazy[bool] | None = None) -> Heading:
    return Heading(*content, level=2, when=when)


def H3(*content: Content[Inline], when: Lazy[bool] | None = None) -> Heading:
    return Heading(*content, level=3, when=when)


def H4(*content: Content[Inline], when: Lazy[bool] | None = None) -> Heading:
    return Heading(*content, level=4, when=when)


def H5(*content: Content[Inline], when: Lazy[bool] | None = None) -> Heading:
    return Heading(*content, level=5, when=when)


def H6(*content: Content[Inline], when: Lazy[bool] | None = None) -> Heading:
    return Heading(*content, level=6, when=when)


class Divider(Node[Block]):
    """Smart inter-block divider: auto-stripped at boundaries, collapsed when adjacent, and rendered as a text rule inside `Quote`."""

    def __init__(self, *, when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        output = compiler.renders(self)
        if compiler.inline_mode:
            return output
        return compiler.fold(lambda frame: DividerMark(partial(output, frame)), output)

    @renders(Target)
    def render_divider(self, compiler: Compiler) -> Any:
        if compiler.inline_mode:
            return compiler.fmt.escape("———")
        return compiler.fmt.render_divider_block(self, inside_quote=compiler.inside_quote)


class Footer(Node[Block]):
    """Document footer block (receives an automatic `Divider` above it in rich formats)."""

    def __init__(
        self,
        *content: Annotated[Content[Inline], Require()],
        when: Lazy[bool] | None = None,
        opts: NodeOpts[Self] = None,
    ) -> None:
        super().__init__(when=when, opts=opts)
        self.content: Final = content

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if required_slots is None:
            raise ComposeError("Footer.compile requires evaluated required_slots")
        content = compiler.renders(self, required_slots)
        if compiler.inline_mode or not compiler.fmt.auto_divider_before_footer:
            return content
        if isinstance(content, Const) and content.value is None:
            return NONE_CONST
        divider = Divider().compile(compiler)

        def render_footer(frame: Frame) -> Any:
            value = content(frame)
            return None if value is None else FooterMark(value, divider(frame))

        return compiler.fold(render_footer, content, divider)


class Anchor(Node[Block]):
    """Named document anchor target for `Ref(label, name=...)`."""

    def __init__(self, name: Lazy[str], *, when: Lazy[bool] | None = None) -> None:
        super().__init__(when=when)
        self.name: Final = name
