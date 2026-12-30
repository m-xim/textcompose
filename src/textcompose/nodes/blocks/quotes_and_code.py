from typing import TYPE_CHECKING, Annotated, Any, Final

from textcompose.core.errors import ComposeError
from textcompose.core.node import Block, BlockContent, Container, Content, Inline, Lazy, Node
from textcompose.core.require import Require
from textcompose.core.runtime.frame import NONE_CONST, Fn, Frame

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class Quote(Container[Block, Block | Inline]):
    """Blockquote container supporting nested blocks, `expandable=True`, and `credit`.

    Inside `Quote`, `Divider()` automatically switches to an inline/text rule via `Compiler(inside_quote=True)`.
    """

    def __init__(
        self,
        *children: Annotated[BlockContent, Require()],
        expandable: Lazy[bool] = False,
        credit: Content[Inline] = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.children: Final = children
        self.expandable: Final = expandable
        self.credit: Final = credit

    def require_context(self, compiler: Compiler) -> Compiler:
        return compiler.with_context(inside_quote=True)

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if required_slots is None:
            raise ComposeError("Quote.compile requires evaluated required_slots")
        quote_c = self.require_context(compiler)
        body_fn = required_slots["children"]
        credit_fn = quote_c.compile_child(self.credit, expected_kind=Inline) if self.credit is not None else NONE_CONST
        exp_raw = quote_c.compile_param(self.expandable)
        exp_fn = compiler.transform(exp_raw, bool)

        if compiler.inline_mode:
            dash = quote_c.fmt.escape("\n— ")
            join_inline = quote_c.fmt.join_inline

            def quote_inline(frame: Frame) -> Any:
                body = body_fn(frame)
                c_out = credit_fn(frame)
                if c_out is not None:
                    return join_inline([body, c_out], dash)
                return body

            return compiler.fold(quote_inline, body_fn, credit_fn)

        return compiler.compile_renders(
            self,
            {"children": body_fn, "expandable": exp_fn, "credit": credit_fn},
        )


class PullQuote(Node[Block]):
    """Editorial pull-quote accepting strictly `Inline` content and optional `credit`."""

    def __init__(
        self,
        *content: Annotated[Content[Inline], Require()],
        credit: Content[Inline] = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.content: Final = content
        self.credit: Final = credit

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if required_slots is None:
            raise ComposeError("PullQuote.compile requires evaluated required_slots")
        text_fn = required_slots["content"]
        credit_fn = compiler.compile_child(self.credit, expected_kind=Inline) if self.credit is not None else NONE_CONST

        if compiler.inline_mode:
            dash = compiler.fmt.escape(" — ")
            join_inline = compiler.fmt.join_inline

            def pq_inline(frame: Frame) -> Any:
                text = text_fn(frame)
                c_out = credit_fn(frame)
                return join_inline([text, c_out], dash) if c_out is not None else text

            return compiler.fold(pq_inline, text_fn, credit_fn)

        return compiler.compile_renders(self, {"content": text_fn, "credit": credit_fn})


class CodeBlock(Node[Block]):
    """Fenced / preformatted code block with optional syntax `lang`."""

    def __init__(
        self,
        code: Annotated[
            Lazy[str],
            Require(lambda value: value is not None and (not isinstance(value, str) or bool(value)), raw=True),
        ],
        *,
        lang: Lazy[str | None] = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.code: Final = code
        self.lang: Final = lang

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if required_slots is None:
            raise ComposeError("CodeBlock.compile requires evaluated required_slots")
        code_fn = compiler.transform(required_slots["code"], str)

        if compiler.inline_mode:
            # The inline package imports block nodes, so resolve Code after initialization.
            from textcompose.nodes.inline import Code

            escaped_code = compiler.bind_text_formatter(code_fn, expected_kind=Inline, apply_rules=False)
            return compiler.compile_renders(Code("x"), {"content": escaped_code})

        lang_raw = compiler.compile_raw(self.lang) if self.lang is not None else NONE_CONST
        lang_fn = compiler.transform(lang_raw, lambda value: str(value) if value else None)
        return compiler.compile_renders(self, {"code": code_fn, "lang": lang_fn})
