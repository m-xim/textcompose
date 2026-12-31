from dataclasses import dataclass
from typing import Any

import pytest

import textcompose as tc
from textcompose import render
from textcompose.core.errors import ComposeError, SchemaError
from textcompose.core.format import Target
from textcompose.core.node import Block, Content, Inline, Lazy, Node, Option
from textcompose.core.registry import renders
from textcompose.nodes.blocks import Doc as _tc_Doc
from textcompose.nodes.blocks import Heading, Paragraph
from textcompose.nodes.blocks import Quote as _tc_Quote
from textcompose.nodes.inline import Bold
from textcompose.nodes.inline import Time as _tc_Time
from textcompose.targets.plain import Plain
from textcompose.targets.telegram import RawHTML, Span
from textcompose.targets.telegram.html import TelegramHTML, serialize_telegram_html
from textcompose.targets.text import TextFormat


def test_node_requires_kind_parameter() -> None:
    with pytest.raises(SchemaError, match="must parameterize Node with a Kind"):
        exec("class Bad(Node): pass", {"Node": Node})


def test_public_node_and_target_modules() -> None:
    from textcompose.nodes import Format, Group, Paragraph
    from textcompose.targets import Target, TelegramHTML

    assert issubclass(TelegramHTML, Target)
    assert render(Group(Paragraph(Format("Hello {name}"))), {"name": "Alice"}, target=TelegramHTML) == "Hello Alice"


def test_node_rejects_non_kind_parameter() -> None:
    with pytest.raises(SchemaError, match="Invalid kind"):
        exec("class Bad(Node[int]): pass", {"Node": Node})


def test_node_rejects_renders_for_another_node() -> None:
    with pytest.raises(SchemaError, match="a Node renders for Formats, not other Nodes"):
        exec(
            """
class Bad(Node[Inline]):
    @renders(Bold)
    def r(self, content: str) -> str:
        return content
""",
            {"Node": Node, "Inline": Inline, "renders": renders, "Bold": Bold},
        )


def test_duplicate_renders_key_in_same_class_raises() -> None:
    with pytest.raises(SchemaError, match="Duplicate key Bold"):
        exec(
            """
class BadFormat(Plain):
    @renders(Bold)
    def b1(self, content: str) -> str:
        return content

    @renders(Bold)
    def b2(self, content: str) -> str:
        return content
""",
            {"Plain": Plain, "renders": renders, "Bold": Bold},
        )


def test_custom_user_node_and_mro_dispatch_priority() -> None:
    class Badge(Node[Inline]):
        def __init__(self, *content: Content[Inline], tone: Lazy[str] = "info") -> None:
            super().__init__()
            self.content = content
            self.tone = tone

        @renders(TextFormat)
        def _text_default(self, content: str, tone: str) -> str:
            return f"[{tone.upper()}: {content}]"

        @renders(TelegramHTML)
        def _html(self, content: Any, tone: str) -> RawHTML | None:
            from html import escape

            attr = escape(tone, quote=True).replace("&#x27;", "'")
            return TelegramHTML.raw(f'<span class="{attr}">{serialize_telegram_html(content)}</span>')

    # 1. Exact `@renders(TelegramHTML)` on Badge beats `@renders(TextFormat)` on Badge
    assert render(Badge("ready", tone='ok"x'), target=TelegramHTML) == "<span class='ok\"x'>ready</span>"
    # 2. `Plain` inherits `TextFormat` and uses `_text_default`
    assert render(Badge("ready"), target=Plain) == "[INFO: ready]"

    # 3. Subclass of `TelegramHTML` in application code beats `Badge._html`!
    class CustomHTML(TelegramHTML):
        @renders(Badge)
        def _custom_badge(self, content: Any, tone: str) -> Span:
            return Span("bold", [f"[{tone}] ", content])

    assert render(Badge("ready", tone="warn"), target=CustomHTML) == "<b>[warn] ready</b>"


def test_unknown_slot_in_renders_raises_compose_error() -> None:
    class BrokenHTML(TelegramHTML):
        @renders(Bold)
        def _broken_bold(self, content: str, nonexistent: str) -> str:
            return f"{content}{nonexistent}"

    with pytest.raises(ComposeError, match="unknown parameter\\(s\\) nonexistent"):
        render(Bold("hi"), target=BrokenHTML)


def test_renderer_receives_empty_children() -> None:
    calls = 0

    class SpyFormat(Plain):
        @renders(Bold)
        def render_bold(self, content: str | None) -> str:
            nonlocal calls
            calls += 1
            return f"**{content if content is not None else 'empty'}**"

    # Empty content is normalized to None and rejected by Bold before rendering.
    assert render(Bold(""), target=SpyFormat) == ""
    assert render(Bold(None, ""), target=SpyFormat) == ""
    dynamic = tc.compile(Bold(tc.D.value), SpyFormat)
    assert dynamic({"value": ""}) == ""
    assert dynamic({"value": "hello"}) == "**hello**"
    assert calls == 1

    # Numeric 0 and False are NOT empty!
    assert render(Bold(0), target=SpyFormat) == "**0**"
    assert render(Bold(False), target=SpyFormat) == "**False**"
    assert calls == 3


def test_time_renders_without_optional_text() -> None:
    value = _tc_Time(1_700_000_000)
    assert 'unix="1700000000"' in render(value, target=TelegramHTML)
    assert render(value, target=Plain)


def test_parameter_only_node_always_renders() -> None:
    class Rule(Node[Block]):
        def __init__(self, width: Lazy[int] = 4) -> None:
            super().__init__()
            self.width = width

        @renders(Target[str])
        def _str(self, width: int) -> str:
            return "=" * width

    assert render(Rule(5), target=Plain) == "====="
    assert render(Rule(3), target=TelegramHTML) == "==="


def test_block_inside_inline_slot_raises_with_tree_path() -> None:
    bad_child: Any = Heading("oops")
    tree = _tc_Doc(_tc_Quote(Paragraph(Bold(bad_child))))
    with pytest.raises(
        ComposeError, match="Heading has kind Block and cannot be placed inside an Inline slot"
    ) as exc_info:
        render(tree, target=Plain)
    notes = "\n".join(exc_info.value.__notes__)
    assert "in Bold" in notes
    assert "in Paragraph" in notes
    assert "in Quote" in notes
    assert "in Doc" in notes


def test_contravariant_typed_options_with_graceful_degradation() -> None:
    @dataclass(frozen=True)
    class SpecialHeadingOpts(Option[Heading]):
        prefix: str = "§ "

    class FancyPlain(Plain):
        @renders(Heading)
        def render_heading(self, content: str | None, opts: SpecialHeadingOpts | None = None) -> str | None:
            return f"{opts.prefix}{content}" if opts and content is not None else content

    h = Heading("Intro") @ SpecialHeadingOpts(prefix=">> ")
    # `FancyPlain` receives `SpecialHeadingOpts` automatically by type annotation
    assert render(h, target=FancyPlain) == ">> Intro"
    # `HTML` and `Plain` silently ignore unfamiliar options without failing
    assert render(h, target=TelegramHTML) == "<b>Intro</b>"
    assert render(h, target=Plain) == "Intro"


def test_target_scoped_options_multi_target_mro_and_repr() -> None:
    class BaseTarget(Plain):
        pass

    class ChildTarget(BaseTarget):
        pass

    class OtherTarget(Plain):
        pass

    @dataclass(frozen=True)
    class TagOpt(Option[Heading]):
        label: str

    @dataclass(frozen=True)
    class BaseTagOpt(TagOpt, target=BaseTarget):
        pass

    @dataclass(frozen=True)
    class ChildTagOpt(TagOpt, target=ChildTarget):
        pass

    @dataclass(frozen=True)
    class OtherTagOpt(TagOpt, target=OtherTarget):
        pass

    class TaggedPlain(Plain):
        @renders(Heading)
        def render_heading(self, content: str | None, opt: TagOpt | None = None) -> str | None:
            return f"[{opt.label}] {content}" if opt and content is not None else content

    class TaggedBase(TaggedPlain, BaseTarget):
        pass

    class TaggedChild(TaggedBase, ChildTarget):
        pass

    class TaggedOther(TaggedPlain, OtherTarget):
        pass

    h = Heading(
        "Intro",
        opts=(
            TagOpt("generic"),
            BaseTagOpt("base"),
            OtherTagOpt("other"),
        ),
    )
    assert render(h, target=TaggedPlain) == "[generic] Intro"
    assert render(h, target=TaggedBase) == "[base] Intro"
    assert render(h, target=TaggedChild) == "[base] Intro"
    assert render(h, target=TaggedOther) == "[other] Intro"

    h2 = h @ ChildTagOpt("child")
    assert render(h2, target=TaggedChild) == "[child] Intro"
    assert render(h2, target=TaggedBase) == "[base] Intro"
    assert render(h2, target=TaggedOther) == "[other] Intro"

    rendered_repr = repr(h2)
    assert "opts=(" in rendered_repr
    assert "BaseTarget." in rendered_repr
    assert "BaseTagOpt(label='base')" in rendered_repr
    assert "ChildTarget." in rendered_repr
    assert "ChildTagOpt(label='child')" in rendered_repr

    from textcompose.nodes import Media
    from textcompose.targets.telegram_rich import TelegramRich

    media_repr = repr(Media("photo.jpg", opts=TelegramRich.media(spoiler=True)))
    assert "TelegramRich.MediaOpts(" in media_repr
    assert "spoiler=True" in media_repr
