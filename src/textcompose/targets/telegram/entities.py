from typing import Any

from textcompose.core.compiler import Compiler
from textcompose.core.errors import ComposeError
from textcompose.core.node import Kind, Lazy
from textcompose.core.registry import renders, resolves
from textcompose.core.runtime.frame import Fn, Frame
from textcompose.nodes.inline import EntityKind, EntityOptions, Text
from textcompose.targets.telegram.base import TelegramTarget
from textcompose.targets.telegram.tree import Span, TelegramNode, tree_plain_text, utf16_len
from textcompose.targets.telegram.types import MessageEntityDict, TelegramEntityType, TelegramTextMessageDict

__all__ = [
    "TelegramEntities",
    "count_telegram_entities_chars",
    "serialize_telegram_entities",
]

_ENTITY_KIND_SPEC: dict[EntityKind, tuple[TelegramEntityType, str]] = {
    EntityKind.HASHTAG: ("hashtag", "#"),
    EntityKind.CASHTAG: ("cashtag", "$"),
    EntityKind.BOT_COMMAND: ("bot_command", "/"),
    EntityKind.MENTION: ("mention", "@"),
    EntityKind.URL: ("url", ""),
    EntityKind.EMAIL: ("email", ""),
    EntityKind.PHONE: ("phone_number", ""),
    EntityKind.BANK_CARD: ("bank_card_number", ""),
    EntityKind.TON_ADDRESS: ("ton_address", ""),
}


def count_telegram_entities_chars(message: TelegramTextMessageDict) -> int:
    """Count characters in a `TelegramEntities` payload using UTF-16 code units."""
    return utf16_len(message["text"])


def serialize_telegram_entities(node: TelegramNode) -> TelegramTextMessageDict:
    """Serialize a `TelegramNode` tree into `{"text": str, "entities": list[MessageEntityDict]}` in one pass."""
    if node is None or node == "":
        return {"text": "", "entities": []}

    texts: list[str] = []
    entities: list[MessageEntityDict] = []
    pos = 0

    def walk(cur: TelegramNode) -> None:
        nonlocal pos
        if cur is None:
            return
        if type(cur) is str:
            if cur:
                texts.append(cur)
                pos += utf16_len(cur)
            return
        if isinstance(cur, list):
            for part in cur:
                walk(part)
            return
        if isinstance(cur, Span):
            start = pos
            slot_idx = len(entities)
            placeholder: MessageEntityDict = {"type": cur.kind, "offset": start, "length": 0}
            entities.append(placeholder)
            if cur.kind in ("code", "pre"):
                raw_code = tree_plain_text(cur.content)
                if raw_code:
                    texts.append(raw_code)
                    pos += utf16_len(raw_code)
            else:
                walk(cur.content)
            length = pos - start
            if length <= 0:
                entities.pop(slot_idx)
                return
            entity: MessageEntityDict = {"type": cur.kind, "offset": start, "length": length}
            if cur.url is not None:
                entity["url"] = cur.url
            if cur.language is not None:
                entity["language"] = cur.language
            if cur.custom_emoji_id is not None:
                entity["custom_emoji_id"] = cur.custom_emoji_id
            if cur.unix_time is not None:
                entity["unix_time"] = cur.unix_time
            if cur.date_time_format is not None:
                entity["date_time_format"] = cur.date_time_format
            entities[slot_idx] = entity

    walk(node)
    return {"text": "".join(texts), "entities": entities}


class TelegramEntities(TelegramTarget[TelegramTextMessageDict]):
    """Native Telegram `text` + `entities` target (`TelegramTextMessageDict`) with exact UTF-16 offsets."""

    parse_mode = None

    @resolves(EntityOptions)
    def resolve_entity_options(self, options: EntityOptions[Any], compiler: Compiler) -> Fn:
        if options.value is None:
            return compiler.fmt.resolve_object(EntityOptions(kind=options.kind, value=None))
        value = compiler.compile_raw(options.value)

        def resolve(frame: Frame) -> EntityOptions[str]:
            resolved = value(frame)
            if not isinstance(resolved, str):
                raise ComposeError("Explicit entity value must be a string")
            return EntityOptions(kind=options.kind, value=resolved)

        return compiler.fold(resolve, value)

    @renders(Text)
    def render_text(
        self,
        content: TelegramNode,
        opts: EntityOptions[str | None] | None = None,
    ) -> TelegramNode:
        if content is None or opts is None:
            return content
        spec = _ENTITY_KIND_SPEC.get(opts.kind)
        if spec is None:
            raise ComposeError(f"Unsupported entity kind: {opts.kind!r}")
        entity_type, prefix = spec
        if opts.value is not None:
            visible = tree_plain_text(content)
            expected = f"{prefix}{opts.value.removeprefix(prefix)}" if prefix else opts.value
            if visible not in (opts.value, expected):
                raise ComposeError(
                    "TelegramEntities cannot preserve an explicit entity value differing from its visible text; "
                    "use TelegramRich or Link"
                )
        return Span(entity_type, content)

    def pack_root(self, value: Any, root_kind: type[Kind] | None, frame: Frame) -> TelegramTextMessageDict:
        return serialize_telegram_entities(value)

    _frame_independent_pack_root = pack_root

    @staticmethod
    def entity(*, kind: EntityKind, value: Lazy[str | None] = None) -> EntityOptions[Lazy[str | None]]:
        return EntityOptions(kind=kind, value=value)


TelegramEntities._default_instance = TelegramEntities()
