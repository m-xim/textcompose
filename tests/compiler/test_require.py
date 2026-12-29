from typing import Annotated, Any

import textcompose as tc
from textcompose.ext import Compiler, Content, Fn, Inline, Lazy, Node, Require, renders
from textcompose.nodes import Bold
from textcompose.targets import Plain


def test_required_parameter_and_predicates() -> None:
    class Value(Node[Inline]):
        def __init__(self, value: Annotated[Lazy[int | None], Require()]) -> None:
            super().__init__()
            self.value = value

        @renders(Plain)
        def render_value(self, value: Any) -> str:
            return f"[{value}]"

    assert tc.render(Value(None)) == ""
    assert tc.render(Value(0)) == "[0]"
    assert tc.render(Value(False)) == "[False]"
    dynamic = tc.compile(Value(tc.D.value))
    assert dynamic({"value": None}) == ""
    assert dynamic({"value": 0}) == "[0]"

    class Positive(Value):
        def __init__(self, value: Annotated[Lazy[int], Require(tc.D > 0)]) -> None:
            super().__init__(value)

    assert tc.render(Positive(0)) == ""
    assert tc.render(Positive(2)) == "[2]"
    assert tc.compile(Positive(tc.D.value))({"value": -1}) == ""


def test_required_content_and_single_evaluation() -> None:
    calls = []

    def value(data: Any) -> str:
        calls.append(data)
        return "ok"

    assert tc.render(Bold(None, "text")) == "text"
    assert tc.render(Bold("")) == ""
    assert tc.render(Bold(value), {"x": 1}) == "ok"
    assert len(calls) == 1


def test_requirement_applies_when_renderer_ignores_slot_and_delegating_compile() -> None:
    class Badge(Node[Inline]):
        def __init__(self, content: Annotated[Content[Inline], Require()]) -> None:
            super().__init__()
            self.content = content

        def compile(self, compiler: Compiler, required_slots: dict[str, Fn]) -> Fn:  # ty: ignore[incompatible-method-override]
            return compiler.renders(self, required_slots)

        @renders(Plain)
        def render_badge(self) -> str:
            return "badge"

    assert tc.render(Badge(None)) == ""
    assert tc.render(Badge("x")) == "badge"


def test_custom_compile_delegating_without_forwarding_required_slots_still_guards_renderer() -> None:
    class DelegatingUpper(Node[Inline]):
        def __init__(self, content: Annotated[Lazy[str | None], Require()]) -> None:
            super().__init__()
            self.content = content

        def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
            return compiler.renders(self)

        @renders(Plain)
        def render_upper(self, content: str) -> str:
            return content.upper()

    assert tc.compile(DelegatingUpper(None))() == ""
    dynamic = tc.compile(DelegatingUpper(tc.D.content))
    assert dynamic({"content": None}) == ""
    assert dynamic({"content": "ok"}) == "OK"


def test_required_standard_nodes_across_targets() -> None:
    from textcompose.nodes import Button, Footer, Heading, Math, Paragraph, Ref
    from textcompose.targets import GitHubFlavoredMarkdown, TelegramHTML, TelegramMarkdownV2

    for target in (Plain, GitHubFlavoredMarkdown, TelegramHTML, TelegramMarkdownV2):
        for make in (Button, Footer, Heading, Math, Paragraph):
            assert tc.render(make(None), target=target) == ""
            renderer = tc.compile(make(tc.D.value), target)
            assert renderer({"value": None}) == ""
            assert renderer({"value": ""}) == ""
            assert renderer({"value": "value"})
        assert tc.render(Ref(None, name="anchor"), target=target) == ""


def test_required_runtime_slots_in_custom_compiler() -> None:
    class RuntimeValue(Node[Inline]):
        def __init__(self, value: Annotated[Lazy[int | None], Require()]) -> None:
            super().__init__()
            self.value = value

        def compile(self, compiler: Compiler, required_slots: dict[str, Fn]) -> Fn:  # ty: ignore[incompatible-method-override]
            return compiler.compile_renders(self, {"value": required_slots["value"]})

        @renders(Plain)
        def render_value(self, value: int) -> str:
            return f"[{value}]"

    view = tc.compile(RuntimeValue(tc.D.value))
    assert view({"value": None}) == ""
    assert view({"value": 0}) == "[0]"


def test_required_slot_preserves_renderer_argument_order_and_short_circuits() -> None:
    events: list[str] = []

    def first(data: Any) -> int:
        events.append("first")
        return 1

    def second(data: Any) -> None:
        events.append("second")

    def third(data: Any) -> int:
        events.append("third")
        return 3

    class Ordered(Node[Inline]):
        def __init__(self, a: Lazy[int], b: Annotated[Lazy[int | None], Require()], c: Lazy[int]) -> None:
            super().__init__()
            self.a, self.b, self.c = a, b, c

        @renders(Plain)
        def render_ordered(self, a: int, b: int, c: int) -> str:
            return f"{a}{b}{c}"

    assert tc.render(Ordered(first, second, third)) == ""
    assert events == ["first", "second"]


def test_custom_compiler_receives_checked_value_once() -> None:
    evaluations: list[str] = []
    checks: list[int | None] = []

    def load(data: Any) -> int | None:
        evaluations.append("load")
        return data["value"]

    def valid(value: int | None) -> bool:
        checks.append(value)
        return value is not None

    class Custom(Node[Inline]):
        def __init__(self, value: Annotated[Lazy[int | None], Require(valid)]) -> None:
            super().__init__()
            self.value = value

        def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
            assert required_slots is not None
            value = required_slots["value"]
            return lambda frame: f"{value(frame)}:{value(frame)}"

    view = tc.compile(Custom(load))
    assert view({"value": 0}) == "0:0"
    assert evaluations == ["load"]
    assert checks == [0]
    assert view({"value": None}) == ""
    assert evaluations == ["load", "load"]
    assert checks == [0, None]


def test_custom_compiler_invalid_constant_still_validates_body() -> None:
    import pytest

    from textcompose.ext import ComposeError

    class Bad(Node[Inline]):
        def __init__(self, value: Annotated[Lazy[int | None], Require()]) -> None:
            super().__init__()
            self.value = value

        def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
            raise ComposeError("invalid body")

    with pytest.raises(ComposeError, match="invalid body"):
        tc.compile(Bad(None))


def test_required_custom_node_constant_is_pruned() -> None:
    from textcompose.core.runtime.frame import NONE_CONST

    class Custom(Node[Inline]):
        def __init__(self, value: Annotated[Lazy[int | None], Require()]) -> None:
            super().__init__()
            self.value = value

        def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
            assert required_slots is not None
            return required_slots["value"]

    assert Compiler(Plain()).compile_node(Custom(None)) is NONE_CONST


def test_custom_compiler_requires_new_signature() -> None:
    import pytest

    from textcompose.ext import ComposeError

    class Old(Node[Inline]):
        def __init__(self, value: Annotated[Lazy[int], Require()]) -> None:
            super().__init__()
            self.value = value

        def compile(self, compiler: Compiler) -> Fn:  # ty: ignore[incompatible-method-override]
            return compiler.compile_raw(self.value)

    with pytest.raises(ComposeError, match="must accept"):
        tc.compile(Old(1))


def test_required_media_map_code_and_quote_dynamic() -> None:
    from textcompose.nodes import CodeBlock, Map, Media, PullQuote, Quote, Section

    for make in (Media, Map, CodeBlock, PullQuote, Quote, Section):
        renderer = tc.compile(make(tc.D.value), Plain)
        assert renderer({"value": None}) == ""
    assert tc.compile(CodeBlock(tc.D.value), Plain)({"value": 0}) == "0"
    assert tc.compile(Media(tc.D.value), Plain)({"value": ""}) == ""
    assert tc.compile(Map(tc.D.value), Plain)({"value": (1, 2)})


def test_required_rule_on_coerced_node() -> None:
    from textcompose import Policy
    from textcompose.nodes import Paragraph

    policy = Policy(nesting_mode="coerce", disallowed_inside={Paragraph: frozenset({Bold})})
    compiler = Compiler(Plain(), policy=policy, ancestors=(Paragraph,))
    calls: list[int] = []

    def value(data: Any) -> str:
        calls.append(1)
        return "ok"

    fn = compiler.compile_node(Bold(value))
    from textcompose.ext import Frame

    assert fn(Frame()) == "ok"
    assert calls == [1]


def test_required_empty_string_parameter_and_raw_mode() -> None:
    class Parameter(Node[Inline]):
        def __init__(self, value: Annotated[Lazy[str], Require()]) -> None:
            super().__init__()
            self.value = value

        @renders(Plain)
        def render_parameter(self, value: str) -> str:
            return f"[{value}]"

    assert tc.render(Parameter("")) == "[]"
    assert tc.compile(Parameter(tc.D.value))({"value": ""}) == "[]"

    class Raw(Node[Inline]):
        def __init__(self, value: Annotated[Lazy[str], Require(lambda value: value == "<&", raw=True)]) -> None:
            super().__init__()
            self.value = value

        @renders(Plain)
        def render_raw(self, value: str) -> str:
            return value

    assert tc.render(Raw("<&")) == "<&"
    assert tc.render(Raw("other")) == ""


def test_custom_coercion_gets_checked_slot_value() -> None:
    from textcompose import Policy
    from textcompose.ext import Frame
    from textcompose.nodes import Paragraph

    calls: list[int] = []

    def value(data: Any) -> str:
        calls.append(1)
        return "ok"

    def coerce(node: Any, compiler: Compiler, frame: Frame, slots: dict[str, Any]) -> str:
        return f"{slots['content']}!"

    policy = Policy(
        nesting_mode="coerce",
        disallowed_inside={Paragraph: frozenset({Bold})},
        coerce_rules={Bold: coerce},
    )
    fn = Compiler(Plain(), policy=policy, ancestors=(Paragraph,)).compile_node(Bold(value))
    assert fn(Frame()) == "ok!"
    assert calls == [1]
