"""Unit tests for Policy, NestingError, LimitError, and TelegramRichPolicy."""

from dataclasses import replace

import pytest

from textcompose.api import render
from textcompose.core.errors import LimitError, NestingError, ValidationError
from textcompose.core.policy import DEFAULT_POLICY, Policy
from textcompose.nodes.blocks import Paragraph, PullQuote, Quote
from textcompose.nodes.control import If
from textcompose.nodes.inline import Bold, Code, Italic
from textcompose.targets import (
    TELEGRAM_CAPTION_POLICY,
    TELEGRAM_POLICY,
    TelegramEntities,
    TelegramHTML,
    TelegramMarkdownV2,
    count_telegram_entities_chars,
)
from textcompose.targets.telegram_rich import (
    TELEGRAM_RICH_CAPTION_POLICY,
    TELEGRAM_RICH_POLICY,
    InputRichMessageDict,
    TelegramRich,
    count_rich_message_chars,
)


def test_strict_nesting_direct_raises():
    tree = Code(Bold("secret"))
    with pytest.raises(NestingError) as exc_info:
        render(tree, target=TelegramRich, policy=TELEGRAM_RICH_POLICY)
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
        render(tree, target=TelegramRich, policy=TELEGRAM_RICH_POLICY)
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
    # Without an explicit policy, TelegramRich does not validate or truncate by default.
    unrestricted = render(Paragraph("x" * 32_500), target=TelegramRich)
    assert count_rich_message_chars(unrestricted) == 32_500
    assert render(Code(Bold("ok")), target=TelegramRich)["blocks"]

    # Opting into TELEGRAM_RICH_POLICY enforces the 32,000-character budget.
    long_msg = render(Paragraph("x" * 5000), target=TelegramRich, policy=TELEGRAM_RICH_POLICY)
    assert count_rich_message_chars(long_msg) == 5000

    truncated = render(Paragraph("x" * 32_500), target=TelegramRich, policy=TELEGRAM_RICH_POLICY)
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

    def tiny_limit(result: InputRichMessageDict) -> None:
        actual = count_rich_message_chars(result)
        if actual > 5:
            raise LimitError("tiny", actual, 5)

    tight = Policy(limits=(tiny_limit,))
    with pytest.raises(LimitError) as exc_info:
        render(Paragraph("123456"), target=TelegramRich, policy=tight)
    assert exc_info.value.limit_name == "tiny"
    assert exc_info.value.actual == 6
    assert exc_info.value.limit == 5


def test_limit_mode_ignore_disables_checks():
    def always_fail(result: object) -> None:
        raise LimitError("tiny", 100, 5)

    policy = replace(
        TELEGRAM_RICH_POLICY,
        limit_mode="ignore",
        limits=(always_fail,),
    )
    msg = render(Paragraph("x" * 32_500), target=TelegramRich, policy=policy)
    assert len(msg["blocks"]) == 1
    assert count_rich_message_chars(msg) == 32_500


def test_default_policy_for_plain_has_no_restrictions():
    assert DEFAULT_POLICY.limits == ()
    assert DEFAULT_POLICY.disallowed_inside == {}
    out = render(Code(Bold("ok")), target="plain")
    assert out == "ok"


@pytest.mark.parametrize("target_cls", [TelegramEntities, TelegramHTML, TelegramMarkdownV2])
def test_telegram_default_and_caption_policies_across_targets(target_cls):
    # By default, validation and truncation are disabled until a policy is explicitly provided.
    assert target_cls.default_policy is DEFAULT_POLICY
    assert render(Code(Bold("unrestricted")), target=target_cls)

    # Opting into TELEGRAM_POLICY enforces Bot API's 4096 UTF-16 code unit limit with formatting-preserving truncation.
    configured = target_cls(policy=TELEGRAM_POLICY)
    truncated = render(Paragraph(Bold("x" * 4100)), target=configured)
    if target_cls is TelegramEntities:
        assert count_telegram_entities_chars(truncated) == 4096
        assert truncated == {
            "text": "x" * 4095 + "…",
            "entities": [{"type": "bold", "offset": 0, "length": 4096}],
        }
    elif target_cls is TelegramHTML:
        assert truncated == f"<b>{'x' * 4095}…</b>"
    else:
        assert truncated == f"*{'x' * 4095}…*"

    # Caption policy enforces Bot API's 1024 UTF-16 code unit limit.
    caption = render(Paragraph(Bold("a" * 1025)), target=target_cls, policy=TELEGRAM_CAPTION_POLICY)
    if target_cls is TelegramEntities:
        assert count_telegram_entities_chars(caption) == 1024
    elif target_cls is TelegramHTML:
        assert caption == f"<b>{'a' * 1023}…</b>"
    else:
        assert caption == f"*{'a' * 1023}…*"

    strict = replace(TELEGRAM_POLICY, limit_mode="strict")
    with pytest.raises(LimitError) as exc_info:
        render(Paragraph("x" * 4097), target=target_cls, policy=strict)
    assert exc_info.value.limit_name == "max_chars"
    assert exc_info.value.actual == 4097
    assert exc_info.value.limit == 4096

    # When TELEGRAM_POLICY is enabled, Telegram Bot API nesting restrictions are enforced.
    with pytest.raises(NestingError):
        render(Code(Bold("secret")), target=configured)
    with pytest.raises(NestingError):
        render(Quote(Quote(Paragraph("nested"))), target=configured)
    with pytest.raises(NestingError):
        render(Quote(PullQuote("nested")), target=configured)
