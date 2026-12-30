from dataclasses import replace
from typing import Any

from textcompose.core.node import Node
from textcompose.core.policy import Policy
from textcompose.nodes.blocks import (
    Buttons,
    CodeBlock,
    Gallery,
    Heading,
    List,
    Map,
    Media,
    PullQuote,
    Quote,
    Table,
)
from textcompose.nodes.inline import (
    Bold,
    Code,
    Italic,
    Link,
    Mark,
    Mention,
    Ref,
    Spoiler,
    Strike,
    Sub,
    Sup,
    Underline,
)
from textcompose.targets.telegram_rich.budget import make_max_length_limit

TELEGRAM_RICH_DISALLOWED_INSIDE: dict[type[Node[Any]], frozenset[type[Node[Any]]]] = {
    Code: frozenset({Bold, Italic, Underline, Strike, Spoiler, Mark, Sub, Sup, Link, Mention, Ref}),
    Heading: frozenset({Quote, Table, List, CodeBlock, Media, Gallery, Map, Buttons}),
    PullQuote: frozenset({Quote, Table, List, CodeBlock}),
}

TELEGRAM_RICH_POLICY = Policy(
    nesting_mode="strict",
    limit_mode="truncate",
    max_blocks=500,
    max_chars=32_000,
    disallowed_inside=TELEGRAM_RICH_DISALLOWED_INSIDE,
    limits=(make_max_length_limit(4096, name="max_text_length"),),
)

TELEGRAM_RICH_CAPTION_POLICY = replace(
    TELEGRAM_RICH_POLICY,
    limits=(make_max_length_limit(1024, name="max_caption_length"),),
)
