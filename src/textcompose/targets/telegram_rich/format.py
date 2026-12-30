from datetime import datetime
from pathlib import PurePosixPath
from typing import Any, Literal

from aiogram.types import (
    InputMediaAnimation,  # noqa: F401
    InputMediaAudio,  # noqa: F401
    InputMediaDocument,  # noqa: F401
    InputMediaPhoto,  # noqa: F401
    InputMediaVideo,  # noqa: F401
    InputMediaVoiceNote,  # noqa: F401
    InputRichBlock,
    InputRichBlockAnimation,  # noqa: F401
    InputRichBlockAudio,  # noqa: F401
    InputRichBlockDivider,
    InputRichBlockDocument,  # noqa: F401
    InputRichBlockParagraph,
    InputRichBlockPhoto,  # noqa: F401
    InputRichBlockUnion,
    InputRichBlockVideo,  # noqa: F401
    InputRichBlockVoiceNote,  # noqa: F401
    InputRichMessage,
    LoginUrl,
    RichText,
    RichTextDateTime,
    RichTextUnion,
    SwitchInlineQueryChosenChat,
    WebAppInfo,
)

from textcompose.core.errors import ComposeError, LimitError  # noqa: F401
from textcompose.core.format import Target
from textcompose.core.node import Kind, Lazy, Node
from textcompose.core.policy import Policy
from textcompose.core.registry import renders
from textcompose.core.runtime.frame import Frame
from textcompose.nodes.inline import EntityKind, EntityOptions, ReferenceOptions
from textcompose.targets.telegram_rich._internal.blocks import RichBlockRenders
from textcompose.targets.telegram_rich._internal.inline import RichInlineRenders
from textcompose.targets.telegram_rich._internal.stream import (
    flatten_rich_blocks_to_inline,
    join_rich_blocks,
    merge_adjacent_strings,
    pack_rich_root,
)
from textcompose.targets.telegram_rich._internal.structured import RichStructuredRenders
from textcompose.targets.telegram_rich.budget import (
    count_rich_message_blocks,
    count_rich_message_chars,
    enforce_rich_budget,
)
from textcompose.targets.telegram_rich.extensions import ButtonOpts, MediaOpts, TableOpts
from textcompose.targets.telegram_rich.policy import TELEGRAM_RICH_POLICY


class TelegramRich(RichInlineRenders, RichBlockRenders, RichStructuredRenders, Target[InputRichMessage]):
    """Structured Telegram Rich Messages format (`InputRichMessage` with Bot API 10.1–10.5 blocks)."""

    parse_mode = None
    auto_divider_before_footer = True
    native_types = (InputRichBlock, RichText)
    default_policy = TELEGRAM_RICH_POLICY

    def __init__(
        self,
        *,
        policy: Policy | None = None,
        is_rtl: bool | None = None,
        skip_entity_detection: bool | None = None,
    ) -> None:
        super().__init__(policy=policy)
        self.is_rtl = is_rtl
        self.skip_entity_detection = skip_entity_detection

    def detect_media_kind(self, src: str, declared: str = "auto") -> str:
        if declared == "auto" and PurePosixPath(src.split("?", 1)[0].split("#", 1)[0]).suffix.lower() in (
            ".ogg",
            ".opus",
        ):
            return "voice"
        return super().detect_media_kind(src, declared)

    def escape(self, text: str) -> str:
        return text

    def escape_param(self, text: str) -> str:
        return text

    def join_inline(self, parts: list[Any], sep: str = "") -> RichTextUnion | None:
        return merge_adjacent_strings(parts, sep=sep)

    def join_blocks(self, blocks: list[Any]) -> list[InputRichBlockUnion] | None:
        return join_rich_blocks(blocks)

    def wrap_auto_paragraph(self, inline_value: Any) -> InputRichBlock:
        if isinstance(inline_value, InputRichBlock):
            return inline_value
        return InputRichBlockParagraph(text=inline_value)

    def render_divider_block(self, node: Node[Any], *, inside_quote: bool = False) -> InputRichBlock:
        if inside_quote:
            return InputRichBlockParagraph(text="———")
        return InputRichBlockDivider()

    def lower_block_to_inline(self, block_output: Any) -> RichTextUnion | None:
        return flatten_rich_blocks_to_inline(block_output)

    def pack_root(self, value: Any, root_kind: type[Kind] | None, frame: Frame) -> InputRichMessage:
        message = pack_rich_root(value)
        updates: dict[str, bool] = {}
        if self.is_rtl is not None:
            updates["is_rtl"] = self.is_rtl
        if self.skip_entity_detection is not None:
            updates["skip_entity_detection"] = self.skip_entity_detection
        return message.model_copy(update=updates) if updates else message

    _frame_independent_pack_root = pack_root

    def apply_limits(self, result: InputRichMessage, policy: Policy) -> InputRichMessage:
        if policy.limit_mode == "ignore":
            return result

        def check(message: InputRichMessage) -> None:
            for name, actual, limit in (
                ("max_blocks", count_rich_message_blocks(message), policy.max_blocks),
                ("max_chars", count_rich_message_chars(message), policy.max_chars),
            ):
                if limit and actual > limit:
                    raise LimitError(name, actual, limit)

        if policy.limit_mode == "truncate" and (policy.max_blocks or policy.max_chars):
            try:
                check(result)
            except LimitError:
                blocks = enforce_rich_budget(
                    result.blocks or [], max_blocks=policy.max_blocks, max_chars=policy.max_chars
                )
                result = result.model_copy(update={"blocks": blocks})
        check(result)
        return result

    _frame_independent_apply_limits = apply_limits

    # --- Built-in Data Rules ---
    @renders(datetime)
    def render_datetime_data(self, dt: datetime) -> RichTextDateTime:
        return self.render_time(dt, None, None)

    # --- Inline Semantic Nodes ---

    # --- Typed Target Option Factories ---
    @staticmethod
    def media(
        *,
        spoiler: Lazy[bool] = False,
        credit: Lazy[str | None] = None,
        width: Lazy[int | None] = None,
        height: Lazy[int | None] = None,
    ) -> MediaOpts:
        return MediaOpts(spoiler=spoiler, credit=credit, width=width, height=height)

    @staticmethod
    def button(
        *,
        callback_data: str | None = None,
        copy_text: str | None = None,
        switch_inline_query: str | None = None,
        style: str | None = None,
        web_app: WebAppInfo | None = None,
        login_url: LoginUrl | None = None,
        switch_inline_query_current_chat: str | None = None,
        switch_inline_query_chosen_chat: SwitchInlineQueryChosenChat | None = None,
        disabled: bool = False,
    ) -> ButtonOpts:
        return ButtonOpts(
            callback_data=callback_data,
            copy_text=copy_text,
            switch_inline_query=switch_inline_query,
            style=style,
            web_app=web_app,
            login_url=login_url,
            switch_inline_query_current_chat=switch_inline_query_current_chat,
            switch_inline_query_chosen_chat=switch_inline_query_chosen_chat,
            disabled=disabled,
        )

    @staticmethod
    def table(
        *,
        compact: bool = False,
        striped: bool = False,
        bordered: bool = False,
    ) -> TableOpts:
        return TableOpts(compact=compact, striped=striped, bordered=bordered)

    @staticmethod
    def entity(*, kind: EntityKind, value: Lazy[str]) -> EntityOptions[Lazy[str]]:
        return EntityOptions(kind=kind, value=value)

    @staticmethod
    def ref(*, kind: Literal["anchor", "definition", "reference"] = "anchor") -> ReferenceOptions:
        return ReferenceOptions(kind=kind)


MediaOpts.target = TelegramRich
ButtonOpts.target = TelegramRich
TableOpts.target = TelegramRich
TelegramRich._default_instance = TelegramRich()
