"""Output budgets belong to target instances, not shared document trees."""

from dataclasses import replace

import pytest

from textcompose import D, Policy, compile, render
from textcompose.core.errors import LimitError, NestingError
from textcompose.nodes import Bold, Code, Doc, Mention, Paragraph, Spoiler
from textcompose.targets import GitHubFlavoredMarkdown, Plain, TelegramHTML, TelegramMarkdownV2
from textcompose.targets.telegram_rich import (
    TELEGRAM_RICH_POLICY,
    InputRichMessageDict,
    TelegramRich,
    count_rich_message_chars,
)


def test_same_document_uses_each_text_target_budget() -> None:
    doc = Doc(Paragraph("abcdefgh"))
    truncate = Policy(max_chars=4, limit_mode="truncate")
    short = Plain(policy=truncate)
    long = Plain()
    assert compile(doc, short, cache=True)() == "abc…"
    assert compile(doc, long, cache=True)() == "abcdefgh"
    assert render(doc, target=TelegramHTML(policy=truncate)) == "abc…"
    assert render(doc, target=TelegramMarkdownV2(policy=truncate)) == "abc…"


def test_rich_truncation_and_policy_validation_are_independent() -> None:
    doc = Doc(Paragraph("abcdef"), Paragraph("ghijkl"))
    target = TelegramRich(policy=replace(TELEGRAM_RICH_POLICY, max_blocks=1, max_chars=0))
    result = render(doc, target=target)
    assert len(result["blocks"]) == 1

    def max_three_chars(res: InputRichMessageDict) -> None:
        actual = count_rich_message_chars(res)
        if actual > 3:
            raise LimitError("max_length", actual, 3)

    policy = replace(target.policy, limits=(max_three_chars,))
    with pytest.raises(LimitError):
        render(doc, target=target, policy=policy)
    ignored = render(doc, target=target, policy=replace(policy, limit_mode="ignore"))
    assert len(ignored["blocks"]) == 2


def test_gfm_does_not_emit_telegram_specific_markup() -> None:
    doc = Paragraph(Mention("Alice", identifier=123), " ", Spoiler("secret"))
    assert render(doc, target=GitHubFlavoredMarkdown) == "Alice secret"
    assert render(doc, target=TelegramHTML) == '<a href="tg://user?id=123">Alice</a> <tg-spoiler>secret</tg-spoiler>'
    assert compile(doc, GitHubFlavoredMarkdown).parse_mode is None


def test_policy_controls_text_limit_modes_and_per_call_override() -> None:
    doc = Paragraph("abcdef")
    target = Plain(policy=Policy(max_chars=3))
    with pytest.raises(LimitError, match="max_chars"):
        render(doc, target=target)
    assert render(doc, target=target, policy=replace(target.policy, limit_mode="truncate")) == "ab…"
    assert render(doc, target=target, policy=replace(target.policy, limit_mode="ignore")) == "abcdef"


def test_target_policy_controls_nesting() -> None:
    view = Code(Bold("hello"))
    assert render(view, target=TelegramRich())["blocks"]
    strict = TelegramRich(policy=TELEGRAM_RICH_POLICY)
    with pytest.raises(NestingError):
        render(view, target=strict)
    relaxed = TelegramRich(policy=replace(TELEGRAM_RICH_POLICY, nesting_mode="ignore"))
    assert render(view, target=relaxed)["blocks"]


def test_unsupported_text_block_limit_is_explicit() -> None:
    with pytest.raises(ValueError, match="max_blocks"):
        compile(Paragraph(D.text), Plain(policy=Policy(max_blocks=1)))


def test_default_unlimited_policy_elides_runtime_limit_call() -> None:
    renderer = compile(Paragraph(D.text), Plain())
    assert renderer.source is not None
    assert "_c_apply_limits" not in renderer.source
    assert "_c_check_limits" not in renderer.source
    assert renderer({"text": "hello"}) == "hello"


def test_rich_strict_mode_rejects_limits_without_truncation() -> None:
    policy = replace(TELEGRAM_RICH_POLICY, limit_mode="strict", max_chars=3)
    with pytest.raises(LimitError, match="max_chars"):
        render(Paragraph("abcdef"), target=TelegramRich(policy=policy))


def test_renderer_cache_distinguishes_policy_overrides() -> None:
    doc = Paragraph("abcdef")
    target = Plain(policy=Policy(max_chars=3, limit_mode="truncate"))
    other = Policy(max_chars=5, limit_mode="truncate")
    first = compile(doc, target, cache=True)
    second = compile(doc, target, policy=other, cache=True)
    assert first() == "ab…"
    assert second() == "abcd…"
    assert compile(doc, target, cache=True) is first
    assert compile(doc, target, policy=other, cache=True) is second


def test_custom_limit_hook_is_not_folded_without_explicit_opt_in() -> None:
    class CountingPlain(Plain):
        calls = 0

        def apply_limits(self, result: str, policy: Policy) -> str:
            self.calls += 1
            return f"{result}:{self.calls}"

    target = CountingPlain()
    renderer = compile(Paragraph("hello"), target)
    assert renderer() == "hello:1"
    assert renderer() == "hello:2"
