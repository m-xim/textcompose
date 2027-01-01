from dataclasses import replace
from typing import Any

from textcompose.core.node import Node
from textcompose.core.policy import Policy
from textcompose.nodes.blocks import PullQuote, Quote
from textcompose.nodes.inline import (
    Bold,
    Code,
    Emoji,
    Italic,
    Link,
    Mark,
    Math,
    Mention,
    Ref,
    Spoiler,
    Strike,
    Sub,
    Sup,
    Time,
    Underline,
)

# Per Telegram Bot API Formatting options:
# - `code` entities cannot contain other entities.
# - `blockquote` / `expandable_blockquote` entities cannot be nested.
TELEGRAM_DISALLOWED_INSIDE: dict[type[Node[Any]], frozenset[type[Node[Any]]]] = {
    Code: frozenset(
        {Bold, Italic, Underline, Strike, Spoiler, Mark, Sub, Sup, Link, Mention, Ref, Emoji, Time, Code, Math}
    ),
    Quote: frozenset({Quote, PullQuote}),
    PullQuote: frozenset({Quote, PullQuote}),
}

# Per Telegram Bot API:
# - `sendMessage` text: 1-4096 characters after entities parsing (UTF-16 code units).
# - Media captions (`sendPhoto`, etc.): 0-1024 characters after entities parsing (UTF-16 code units).
TELEGRAM_POLICY = Policy(
    nesting_mode="strict",
    limit_mode="truncate",
    max_chars=4096,
    disallowed_inside=TELEGRAM_DISALLOWED_INSIDE,
)

TELEGRAM_CAPTION_POLICY = replace(
    TELEGRAM_POLICY,
    max_chars=1024,
)
