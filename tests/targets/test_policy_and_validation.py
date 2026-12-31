"""Unit tests for Policy, NestingError, LimitError, and TelegramRichPolicy."""

from dataclasses import replace

import pytest

from textcompose.api import render
from textcompose.core.errors import LimitError, NestingError, ValidationError
from textcompose.core.policy import DEFAULT_POLICY, Policy
from textcompose.nodes.blocks import Paragraph
from textcompose.nodes.control import If
from textcompose.nodes.inline import Bold, Code, Italic
from textcompose.targets.telegram_rich import (
    TELEGRAM_RICH_CAPTION_POLICY,
    TELEGRAM_RICH_POLICY,
    TelegramRich,
    count_rich_message_chars,
    make_max_length_limit,
)


def test_strict_nesting_direct_raises():
    tree = Code(Bold("secret"))
    with pytest.raises(NestingError) as exc_info:
        render(tree, target=TelegramRich)
    err = exc_info.value
    assert isinstance(err, ValidationError)
    assert err.node_type is Bold
    assert Code in err.ancestors


def test_strict_nesting_transitive_through_control_nodes():
    tree = Code(
        If(
            True,
            Italic(Bold("a")),
        )
    )
    with pytest.raises(NestingError) as exc_info:
        render(tree, target=TelegramRich)
    err = exc_info.value
    assert err.node_type is Italic
    assert Code in err.ancestors
    assert If in err.ancestors


def test_coerce_nesting_unwraps_disallowed_node():
    policy = replace(TELEGRAM_RICH_POLICY, nesting_mode="coerce")
    tree = Code(Bold("hello"), " ", Italic("world"))
    msg = render(tree, target=TelegramRich, policy=policy)
    assert msg["blocks"] == [{"type": "paragraph", "text": {"type": "code", "text": "hello world"}}]


def test_ignore_nesting_allows_disallowed_node():
    policy = replace(TELEGRAM_RICH_POLICY, nesting_mode="ignore")
    tree = Code(Bold("hello"))
    msg = render(tree, target=TelegramRich, policy=policy)
    assert len(msg["blocks"]) == 1
    assert msg["blocks"][0]["type"] == "paragraph"


def test_default_rich_policy_allows_long_messages_and_truncates_at_max_chars():
    long_msg = render(Paragraph("x" * 5000), target=TelegramRich)
    assert count_rich_message_chars(long_msg) == 5000

    truncated = render(Paragraph("x" * 32_500), target=TelegramRich)
    assert count_rich_message_chars(truncated) == 32_000
    assert truncated["blocks"] == [{"type": "paragraph", "text": "x" * 31_999 + "…"}]


def test_limit_error_raised_and_has_metadata():
    strict_policy = replace(TELEGRAM_RICH_POLICY, limit_mode="strict")
    with pytest.raises(LimitError) as exc_info:
        render(Paragraph("x" * 32_001), target=TelegramRich, policy=strict_policy)
    err = exc_info.value
    assert err.limit_name == "max_chars"
    assert err.actual == 32_001
    assert err.limit == 32_000


def test_caption_policy_and_custom_limit_override():
    truncated = render(Paragraph("a" * 1025), target=TelegramRich, policy=TELEGRAM_RICH_CAPTION_POLICY)
    assert count_rich_message_chars(truncated) == 1024
    assert truncated["blocks"] == [{"type": "paragraph", "text": "a" * 1023 + "…"}]

    strict_caption = replace(TELEGRAM_RICH_CAPTION_POLICY, limit_mode="strict")
    with pytest.raises(LimitError) as exc_info:
        render(Paragraph("a" * 1025), target=TelegramRich, policy=strict_caption)
    assert exc_info.value.limit_name == "max_chars"
    assert exc_info.value.actual == 1025
    assert exc_info.value.limit == 1024

    tight = Policy(limits=(make_max_length_limit(5, name="tiny"),))
    with pytest.raises(LimitError) as exc_info:
        render(Paragraph("123456"), target=TelegramRich, policy=tight)
    assert exc_info.value.limit_name == "tiny"
    assert exc_info.value.actual == 6
    assert exc_info.value.limit == 5


def test_limit_mode_ignore_disables_checks():
    policy = replace(
        TELEGRAM_RICH_POLICY,
        limit_mode="ignore",
        limits=(make_max_length_limit(5, name="tiny"),),
    )
    msg = render(Paragraph("x" * 32_500), target=TelegramRich, policy=policy)
    assert len(msg["blocks"]) == 1
    assert count_rich_message_chars(msg) == 32_500


def test_default_policy_for_plain_has_no_restrictions():
    assert DEFAULT_POLICY.limits == ()
    assert DEFAULT_POLICY.disallowed_inside == {}
    out = render(Code(Bold("ok")), target="plain")
    assert out == "ok"
