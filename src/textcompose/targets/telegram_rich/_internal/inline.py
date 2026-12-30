from datetime import datetime
from typing import Any

from textcompose.core.compiler import Compiler
from textcompose.core.errors import ComposeError
from textcompose.core.node import Block
from textcompose.core.registry import renders, resolves
from textcompose.core.runtime.frame import Fn, Frame
from textcompose.nodes.blocks import Button
from textcompose.nodes.inline import (
    Bold,
    Code,
    Emoji,
    EntityKind,
    EntityOptions,
    Italic,
    Link,
    Mark,
    Math,
    Mention,
    Ref,
    ReferenceOptions,
    Spoiler,
    Strike,
    Sub,
    Sup,
    Text,
    Time,
    Underline,
)
from textcompose.targets.telegram_rich._internal.buttons import make_rich_button
from textcompose.targets.telegram_rich._internal.stream import rich_text_to_plain
from textcompose.targets.telegram_rich.types import (
    RichBlock,
    RichTextAnchorLinkDict,
    RichTextBoldDict,
    RichTextButtonDict,
    RichTextCodeDict,
    RichTextDateTimeDict,
    RichTextEmailAddressDict,
    RichTextItalicDict,
    RichTextMarkedDict,
    RichTextMathematicalExpressionDict,
    RichTextPhoneNumberDict,
    RichTextReferenceDict,
    RichTextReferenceLinkDict,
    RichTextSpoilerDict,
    RichTextStrikethroughDict,
    RichTextSubscriptDict,
    RichTextSuperscriptDict,
    RichTextUnderlineDict,
    RichTextUnion,
    RichTextUrlDict,
)
from textcompose.targets.text import format_time_fallback


class RichInlineRenders:
    @resolves(EntityOptions)
    def resolve_entity_options(self, options: EntityOptions[Any], compiler: Compiler) -> Fn:
        value = compiler.compile_raw(options.value)

        def resolve(frame: Frame) -> EntityOptions[str]:
            resolved = value(frame)
            if not isinstance(resolved, str):
                raise ComposeError("Explicit entity value must be a string")
            return EntityOptions(kind=options.kind, value=resolved)

        return compiler.fold(resolve, value)

    @renders(Text)
    def render_text(
        self, content: RichTextUnion | None, opts: EntityOptions[str] | None = None
    ) -> RichTextUnion | None:
        if content is None or opts is None:
            return content
        value = opts.value
        match opts.kind:
            case EntityKind.HASHTAG:
                return {"type": "hashtag", "text": content, "hashtag": value}
            case EntityKind.CASHTAG:
                return {"type": "cashtag", "text": content, "cashtag": value}
            case EntityKind.BOT_COMMAND:
                return {"type": "bot_command", "text": content, "bot_command": value}
            case EntityKind.MENTION:
                return {"type": "mention", "text": content, "username": value}
            case EntityKind.URL:
                return {"type": "url", "text": content, "url": value}
            case EntityKind.EMAIL:
                return {"type": "email_address", "text": content, "email_address": value}
            case EntityKind.PHONE:
                return {"type": "phone_number", "text": content, "phone_number": value}
            case EntityKind.BANK_CARD:
                return {"type": "bank_card_number", "text": content, "bank_card_number": value}
            case EntityKind.TON_ADDRESS:
                return {"type": "ton_address", "text": content, "address": value}
        raise ComposeError(f"Unsupported entity kind: {opts.kind!r}")

    @renders(Button)
    def render_button(self, text: RichTextUnion, url: str | None, node: Button) -> RichTextButtonDict | None:
        return {"type": "button", "button": make_rich_button(text, url, node)}

    @renders(Bold)
    def render_bold(self, content: RichTextUnion) -> RichTextBoldDict | None:
        return {"type": "bold", "text": content}

    @renders(Italic)
    def render_italic(self, content: RichTextUnion) -> RichTextItalicDict | None:
        return {"type": "italic", "text": content}

    @renders(Underline)
    def render_underline(self, content: RichTextUnion) -> RichTextUnderlineDict | None:
        return {"type": "underline", "text": content}

    @renders(Strike)
    def render_strike(self, content: RichTextUnion) -> RichTextStrikethroughDict | None:
        return {"type": "strikethrough", "text": content}

    @renders(Spoiler)
    def render_spoiler(self, content: RichTextUnion) -> RichTextSpoilerDict | None:
        return {"type": "spoiler", "text": content}

    @renders(Mark)
    def render_mark(self, content: RichTextUnion) -> RichTextMarkedDict | None:
        return {"type": "marked", "text": content}

    @renders(Sub)
    def render_sub(self, content: RichTextUnion) -> RichTextSubscriptDict | None:
        return {"type": "subscript", "text": content}

    @renders(Sup)
    def render_sup(self, content: RichTextUnion) -> RichTextSuperscriptDict | None:
        return {"type": "superscript", "text": content}

    @renders(Code)
    def render_code(self, content: RichTextUnion) -> RichTextCodeDict | None:
        return {"type": "code", "text": content}

    @renders(Link)
    def render_link(
        self,
        content: RichTextUnion,
        url: str,
    ) -> RichTextUrlDict | RichTextEmailAddressDict | RichTextPhoneNumberDict | RichTextAnchorLinkDict | None:
        if url.startswith("mailto:"):
            return {"type": "email_address", "text": content, "email_address": url.removeprefix("mailto:")}
        if url.startswith("tel:"):
            return {"type": "phone_number", "text": content, "phone_number": url.removeprefix("tel:")}
        if url.startswith("#"):
            return {"type": "anchor_link", "text": content, "anchor_name": url.removeprefix("#")}
        return {"type": "url", "text": content, "url": url}

    @renders(Mention)
    def render_mention(self, content: RichTextUnion, identifier: int | str | None) -> RichTextUnion | None:
        if identifier is None:
            return content
        if isinstance(identifier, str) and identifier.startswith("@"):
            return {"type": "url", "text": content, "url": f"https://t.me/{identifier.removeprefix('@')}"}
        return {"type": "url", "text": content, "url": f"tg://user?id={int(identifier)}"}

    @renders(Emoji)
    def render_emoji(self, fallback: RichTextUnion, identifier: str | None) -> RichTextUnion | None:
        if identifier is None:
            return fallback
        return {
            "type": "custom_emoji",
            "alternative_text": rich_text_to_plain(fallback),
            "custom_emoji_id": identifier,
        }

    @renders(Time)
    def render_time(self, dt: datetime | int, fmt: str | None, text: RichTextUnion | None) -> RichTextDateTimeDict:
        unix_ts = dt if isinstance(dt, int) else int(dt.timestamp())
        return {
            "type": "date_time",
            "unix_time": unix_ts,
            "date_time_format": fmt if fmt is not None else "dt",
            "text": text if text is not None else format_time_fallback(dt, fmt, None),
        }

    @renders(Ref)
    def render_ref(
        self, content: RichTextUnion, name: str, opts: ReferenceOptions | None = None
    ) -> RichTextAnchorLinkDict | RichTextReferenceDict | RichTextReferenceLinkDict | None:
        if opts and opts.kind == "definition":
            return {"type": "reference", "text": content, "name": name}
        if opts and opts.kind == "reference":
            return {"type": "reference_link", "text": content, "reference_name": name}
        return {"type": "anchor_link", "text": content, "anchor_name": name}

    @renders(Math)
    def render_math(
        self, latex: RichTextUnion, node: Math[Any]
    ) -> RichTextMathematicalExpressionDict | RichBlock | None:
        latex_str = latex if isinstance(latex, str) else str(latex)
        if node.effective_kind is Block:
            return RichBlock(type="mathematical_expression", expression=latex_str)
        return {"type": "mathematical_expression", "expression": latex_str}
