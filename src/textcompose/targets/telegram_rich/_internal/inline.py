from datetime import datetime
from typing import Any

from aiogram.types import (
    InputRichBlockMathematicalExpression,
    RichTextAnchorLink,
    RichTextBankCardNumber,
    RichTextBold,
    RichTextBotCommand,
    RichTextButton,
    RichTextCashtag,
    RichTextCode,
    RichTextCustomEmoji,
    RichTextDateTime,
    RichTextEmailAddress,
    RichTextHashtag,
    RichTextItalic,
    RichTextMarked,
    RichTextMathematicalExpression,
    RichTextMention,
    RichTextPhoneNumber,
    RichTextReference,
    RichTextReferenceLink,
    RichTextSpoiler,
    RichTextStrikethrough,
    RichTextSubscript,
    RichTextSuperscript,
    RichTextTonAddress,
    RichTextUnderline,
    RichTextUnion,
    RichTextUrl,
)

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
from textcompose.targets.telegram_rich._internal.stream import (
    rich_text_to_plain,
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
                return RichTextHashtag(text=content, hashtag=value)
            case EntityKind.CASHTAG:
                return RichTextCashtag(text=content, cashtag=value)
            case EntityKind.BOT_COMMAND:
                return RichTextBotCommand(text=content, bot_command=value)
            case EntityKind.MENTION:
                return RichTextMention(text=content, username=value)
            case EntityKind.URL:
                return RichTextUrl(text=content, url=value)
            case EntityKind.EMAIL:
                return RichTextEmailAddress(text=content, email_address=value)
            case EntityKind.PHONE:
                return RichTextPhoneNumber(text=content, phone_number=value)
            case EntityKind.BANK_CARD:
                return RichTextBankCardNumber(text=content, bank_card_number=value)
            case EntityKind.TON_ADDRESS:
                return RichTextTonAddress(text=content, address=value)
        raise ComposeError(f"Unsupported entity kind: {opts.kind!r}")

    @renders(Button)
    def render_button(self, text: RichTextUnion, url: str | None, node: Button) -> RichTextButton | None:
        return RichTextButton(button=make_rich_button(text, url, node))

    @renders(Bold)
    def render_bold(self, content: RichTextUnion) -> RichTextBold | None:
        return RichTextBold(text=content)

    @renders(Italic)
    def render_italic(self, content: RichTextUnion) -> RichTextItalic | None:
        return RichTextItalic(text=content)

    @renders(Underline)
    def render_underline(self, content: RichTextUnion) -> RichTextUnderline | None:
        return RichTextUnderline(text=content)

    @renders(Strike)
    def render_strike(self, content: RichTextUnion) -> RichTextStrikethrough | None:
        return RichTextStrikethrough(text=content)

    @renders(Spoiler)
    def render_spoiler(self, content: RichTextUnion) -> RichTextSpoiler | None:
        return RichTextSpoiler(text=content)

    @renders(Mark)
    def render_mark(self, content: RichTextUnion) -> RichTextMarked | None:
        return RichTextMarked(text=content)

    @renders(Sub)
    def render_sub(self, content: RichTextUnion) -> RichTextSubscript | None:
        return RichTextSubscript(text=content)

    @renders(Sup)
    def render_sup(self, content: RichTextUnion) -> RichTextSuperscript | None:
        return RichTextSuperscript(text=content)

    @renders(Code)
    def render_code(self, content: RichTextUnion) -> RichTextCode | None:
        return RichTextCode(text=content)

    @renders(Link)
    def render_link(
        self,
        content: RichTextUnion,
        url: str,
    ) -> RichTextUrl | RichTextEmailAddress | RichTextPhoneNumber | RichTextAnchorLink | None:
        if url.startswith("mailto:"):
            return RichTextEmailAddress(text=content, email_address=url.removeprefix("mailto:"))
        if url.startswith("tel:"):
            return RichTextPhoneNumber(text=content, phone_number=url.removeprefix("tel:"))
        if url.startswith("#"):
            return RichTextAnchorLink(text=content, anchor_name=url.removeprefix("#"))
        return RichTextUrl(text=content, url=url)

    @renders(Mention)
    def render_mention(self, content: RichTextUnion, identifier: int | str | None) -> RichTextUnion | None:
        if identifier is None:
            return content
        if isinstance(identifier, str) and identifier.startswith("@"):
            return RichTextUrl(text=content, url=f"https://t.me/{identifier.removeprefix('@')}")
        return RichTextUrl(text=content, url=f"tg://user?id={int(identifier)}")

    @renders(Emoji)
    def render_emoji(self, fallback: RichTextUnion, identifier: str | None) -> RichTextUnion | None:
        if identifier is None:
            return fallback
        return RichTextCustomEmoji(alternative_text=rich_text_to_plain(fallback), custom_emoji_id=identifier)

    @renders(Time)
    def render_time(self, dt: datetime | int, fmt: str | None, text: RichTextUnion | None) -> RichTextDateTime:
        unix_ts = dt if isinstance(dt, int) else int(dt.timestamp())
        return RichTextDateTime(
            unix_time=unix_ts,
            date_time_format=fmt if fmt is not None else "dt",
            text=text if text is not None else format_time_fallback(dt, fmt, None),
        )

    @renders(Ref)
    def render_ref(
        self, content: RichTextUnion, name: str, opts: ReferenceOptions | None = None
    ) -> RichTextAnchorLink | RichTextReference | RichTextReferenceLink | None:
        if opts and opts.kind == "definition":
            return RichTextReference(text=content, name=name)
        if opts and opts.kind == "reference":
            return RichTextReferenceLink(text=content, reference_name=name)
        return RichTextAnchorLink(text=content, anchor_name=name)

    @renders(Math)
    def render_math(
        self, latex: RichTextUnion, node: Math[Any]
    ) -> RichTextMathematicalExpression | InputRichBlockMathematicalExpression | None:
        latex_str = latex if isinstance(latex, str) else str(latex)
        if node.effective_kind is Block:
            return InputRichBlockMathematicalExpression(expression=latex_str)
        return RichTextMathematicalExpression(expression=latex_str)
