"""Unit tests for Policy, NestingError, LimitError, and TelegramRichPolicy."""

from dataclasses import replace

import pytest
from aiogram.types import InputRichBlockParagraph, RichTextCode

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
    assert msg.blocks == [InputRichBlockParagraph(text=RichTextCode(text="hello world"))]


def test_ignore_nesting_allows_disallowed_node():
    policy = replace(TELEGRAM_RICH_POLICY, nesting_mode="ignore")
    tree = Code(Bold("hello"))
    msg = render(tree, target=TelegramRich, policy=policy)
    assert msg.blocks is not None
    assert len(msg.blocks) == 1
    assert isinstance(msg.blocks[0], InputRichBlockParagraph)


def test_limit_error_raised_and_has_metadata():
    tree = Paragraph("x" * 4097)
    with pytest.raises(LimitError) as exc_info:
        render(tree, target=TelegramRich)
    err = exc_info.value
    assert err.limit_name == "max_text_length"
    assert err.actual == 4097
    assert err.limit == 4096


def test_caption_policy_and_custom_limit_override():
    tree = Paragraph("a" * 1025)
    with pytest.raises(LimitError) as exc_info:
        render(tree, target=TelegramRich, policy=TELEGRAM_RICH_CAPTION_POLICY)
    assert exc_info.value.limit_name == "max_caption_length"
    assert exc_info.value.limit == 1024

    tight = Policy(limits=(make_max_length_limit(5, name="tiny"),))
    with pytest.raises(LimitError) as exc_info:
        render(Paragraph("123456"), target=TelegramRich, policy=tight)
    assert exc_info.value.limit_name == "tiny"
    assert exc_info.value.actual == 6
    assert exc_info.value.limit == 5


def test_limit_mode_ignore_disables_checks():
    policy = replace(TELEGRAM_RICH_POLICY, limit_mode="ignore")
    msg = render(Paragraph("x" * 5000), target=TelegramRich, policy=policy)
    assert msg.blocks is not None
    assert len(msg.blocks) == 1


def test_default_policy_for_plain_has_no_restrictions():
    assert DEFAULT_POLICY.limits == ()
    assert DEFAULT_POLICY.disallowed_inside == {}
    out = render(Code(Bold("ok")), target="plain")
    assert out == "ok"
