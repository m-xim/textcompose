from typing import Any

import textcompose as tc
from textcompose import nodes
from textcompose.ext import (
    Compiler,
    Const,
    Content,
    Fn,
    Frame,
    Inline,
    Items,
    Node,
    Target,
    renders,
    resolves,
)
from textcompose.targets import Plain, TelegramHTML


def test_public_extension_node_and_target_dispatch() -> None:
    class Badge(Node[Inline]):
        def __init__(self, *content: Content[Inline]) -> None:
            super().__init__()
            self.content = content

        @renders(Plain)
        def plain(self, content: str) -> str:
            return f"[{content}]"

    class CustomPlain(Plain):
        @renders(Badge)
        def badge(self, content: str) -> str:
            return f"<{content}>"

    assert tc.render(Badge("ready")) == "[ready]"
    assert tc.render(Badge("ready"), target=CustomPlain) == "<ready>"


def test_public_extension_compiler() -> None:
    class Computed(Node[Inline]):
        def compile(self, compiler: Compiler) -> Fn:  # ty: ignore[incompatible-method-override]
            return compiler.map(lambda value: f"<{value}>", tc.D.name)

    renderer = tc.compile(Computed(), TelegramHTML)
    assert isinstance(renderer, tc.Renderer)
    assert renderer({"name": "Ada"}) == "&lt;Ada&gt;"
    assert Const("ready")(Frame()) == "ready"


def test_custom_compile_can_delegate_to_renders() -> None:
    class Badge(Node[Inline]):
        def __init__(self, content: Content[Inline], *, when: Any = None) -> None:
            super().__init__(when=when)
            self.content = content

        @renders(Plain)
        def plain(self, content: str) -> str:
            return f"[{content}]"

        @renders(TelegramHTML)
        def html(self, content: str) -> str:
            return f"<b>{content}</b>"

    class DelegatingBadge(Badge):
        def compile(self, compiler: Compiler) -> Fn:  # ty: ignore[incompatible-method-override]
            return super().compile(compiler)

    class ExplicitBadge(Badge):
        def compile(self, compiler: Compiler) -> Fn:  # ty: ignore[incompatible-method-override]
            return compiler.renders(self)

    class CustomPlain(Plain):
        @renders(Badge)
        def badge(self, content: str) -> str:
            return f"override:{content}"

    for cls in (Badge, DelegatingBadge, ExplicitBadge):
        view = cls(tc.D.name, when=tc.D.show)
        assert tc.render(view, {"name": "<Ada>", "show": True}, target=TelegramHTML) == "<b>&lt;Ada&gt;</b>"
        assert tc.render(view, {"name": "Ada", "show": True}, target=CustomPlain) == "override:Ada"
        assert tc.render(view, {"name": "Ada", "show": False}, target=TelegramHTML) == ""


def test_public_extension_resolver() -> None:
    class Value:
        pass

    class CustomPlain(Plain):
        @resolves(Value)
        def value(self, raw: Value) -> Fn:
            return lambda frame: frame.data["name"]

    value: Any = Value()
    assert tc.render(nodes.Text(value), {"name": "Ada"}, target=CustomPlain) == "Ada"


def test_constant_body_does_not_fold_frame_dependent_target_packing() -> None:
    class ContextPlain(Plain):
        def pack_root(self, value: Any, root_kind: Any, frame: Frame) -> str:
            return f"{value}:{frame.data['name']}:{frame.env.locale}:{frame.draft}"

    renderer = tc.compile("fixed", ContextPlain)
    assert not renderer.is_constant
    assert renderer({"name": "Ada"}, locale="ru", draft=True) == "fixed:Ada:ru:True"
    assert renderer({"name": "Bob"}, locale="en") == "fixed:Bob:en:False"


def test_custom_structured_target_packs_constant_body_per_frame() -> None:
    class Structured(Target[dict[str, Any]]):
        def escape(self, text: str) -> str:
            return text

        def escape_param(self, text: str) -> str:
            return text

        def join_inline(self, parts: list[Any], sep: str = "") -> str:
            return sep.join(parts)

        def join_blocks(self, blocks: list[Any]) -> str:
            return "\n".join(blocks)

        def pack_root(self, value: Any, root_kind: Any, frame: Frame) -> dict[str, Any]:
            return {"content": value, "draft": frame.draft, "language": frame.env.language}

    renderer = tc.compile("fixed", Structured)
    assert renderer(draft=True, language="ru") == {"content": "fixed", "draft": True, "language": "ru"}
    assert renderer(language="en") == {"content": "fixed", "draft": False, "language": "en"}


def test_telegram_rich_dispatch_keeps_node_and_subclass_precedence() -> None:
    from aiogram.types import InputRichBlockParagraph

    from textcompose.targets.telegram_rich import TelegramRich

    class Badge(Node[Inline]):
        def __init__(self, *content: Content[Inline]) -> None:
            super().__init__()
            self.content = content

        @renders(TelegramRich)
        def rich(self, content: str) -> str:
            return f"node:{content}"

    class CustomRich(TelegramRich):
        @renders(Badge)
        def badge(self, content: str) -> str:
            return f"target:{content}"

    base = tc.render(Badge("ok"), target=TelegramRich)
    custom = tc.render(Badge("ok"), target=CustomRich)
    assert base.blocks == [InputRichBlockParagraph(text="node:ok")]
    assert custom.blocks == [InputRichBlockParagraph(text="target:ok")]


def test_wide_renderer_binds_slots_in_signature_order_with_current_context() -> None:
    calls: list[str] = []

    def first(data):
        calls.append("first")
        return data["first"]

    def second(data):
        calls.append("second")
        return data["second"]

    class Wide(Node[Inline]):
        def __init__(self, first: Content[Inline], second: Content[Inline], label: Content[Inline]) -> None:
            super().__init__()
            self.first = first
            self.second = second
            self.label = label

        @renders(Plain)
        def plain(self, second, env, label, frame, first):
            return f"{second}:{env.locale}:{label}:{frame.draft}:{first}"

    renderer = tc.compile(Wide(first, second, "fixed"))
    assert calls == []
    assert renderer({"first": "A", "second": "B"}, locale="ru", draft=True) == "B:ru:fixed:True:A"
    assert renderer({"first": "C", "second": "D"}, locale="en") == "D:en:fixed:False:C"
    assert calls == ["second", "first", "second", "first"]


def test_items_slot_preserves_rendered_children_and_filters_missing_values() -> None:
    class ItemList(Node[Inline]):
        def __init__(self, *parts: Items[Inline]) -> None:
            super().__init__()
            self.parts = parts

        @renders(TelegramHTML)
        def html(self, parts):
            return "|".join(parts) if parts is not None else "empty"

    assert tc.render(ItemList(), target=TelegramHTML) == "empty"
    assert tc.compile(ItemList("one", "two"), TelegramHTML)() == "one|two"
    renderer = tc.compile(ItemList(tc.D.first, tc.D.second), TelegramHTML)
    assert renderer({"first": "<a>"}) == "&lt;a&gt;"
    assert renderer({"first": 0, "second": False}) == "0|False"
    assert renderer({}) == "empty"


def test_runtime_coercion_and_expression_resolution_receive_compiler() -> None:
    from textcompose.core.policy import Policy
    from textcompose.core.runtime.frame import EMPTY_FRAME
    from textcompose.nodes.blocks import Paragraph
    from textcompose.targets.plain import Plain

    seen = []

    def coerce(node, compiler, frame):
        seen.append(compiler)
        return compiler.compile_inline_seq(node.content)(frame)

    policy = Policy(coerce_rules={Paragraph: coerce})
    compiler = Compiler(Plain(), policy=policy)
    node = Paragraph("hello")
    assert policy.coerce_node(node, compiler, EMPTY_FRAME) == "hello"
    assert policy.compile_coerced_node(node, compiler)(EMPTY_FRAME) == "hello"
    assert seen == [compiler, compiler]
    assert compiler.fmt.resolve_expr("value", compiler, EMPTY_FRAME) == "value"


def test_renderers_receive_prepared_constructor_fields_and_node() -> None:
    class CustomPlain(Plain):
        @renders(nodes.Map)
        def custom_map(self, coords: tuple[float, float], node: nodes.Map) -> str:
            return f"{coords[0]}:{coords[1]}:{type(node).__name__}"

        @renders(nodes.List)
        def custom_list(self, children: list[tuple[str, bool | None]]) -> str:
            return ",".join(text for text, _ in children)

        @renders(nodes.Media)
        def custom_media(self, src: str, kind: str) -> str:
            return f"{kind}:{src}"

        @renders(nodes.Section)
        def custom_section(self, children: str) -> str:
            return f"section:{children}"

    assert tc.render(nodes.Map(tc.D.point), {"point": (1, 2)}, target=CustomPlain) == "1.0:2.0:Map"
    assert tc.render(nodes.List("one", "two"), target=CustomPlain) == "one,two"
    assert tc.render(nodes.Media("x.jpg"), target=CustomPlain) == "photo:x.jpg"
    assert tc.render(nodes.Section("body"), target=CustomPlain) == "section:body"


def test_required_block_children_are_reused_by_custom_renderers() -> None:
    calls: list[str] = []

    def content(data: Any) -> str:
        calls.append("content")
        return data["value"]

    class CustomPlain(Plain):
        @renders(nodes.Section)
        def section(self, children: str, node: nodes.Section) -> str:
            return f"section:{children}:{type(node).__name__}"

        @renders(nodes.Quote)
        def quote(self, children: str) -> str:
            return f"quote:{children}"

        @renders(nodes.PullQuote)
        def pull_quote(self, content: str) -> str:
            return f"pull:{content}"

    assert tc.render(nodes.Section(content), {"value": "one"}, target=CustomPlain) == "section:one:Section"
    assert tc.render(nodes.Quote(content), {"value": "two"}, target=CustomPlain) == "quote:two"
    assert tc.render(nodes.PullQuote(content), {"value": "three"}, target=CustomPlain) == "pull:three"
    assert calls == ["content", "content", "content"]
