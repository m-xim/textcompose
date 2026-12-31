"""Tests for tree compilation (`tc.compile`, `Renderer`, `Compiler`), compile-time actions & constant folding,
unused parameter skipping, caching, and writing custom extensions BOTH with and without `Compiler`.
"""

import gc
import weakref
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from decimal import Decimal
from threading import Barrier
from typing import TYPE_CHECKING, Any

import pytest

from textcompose import D, L, compile
from textcompose.api import Renderer
from textcompose.core.compiler import Compiler
from textcompose.core.errors import ComposeError, LimitError, NestingError
from textcompose.core.node import Content, Inline, Lazy, Node, Option
from textcompose.core.registry import renders, resolves
from textcompose.core.runtime.frame import Const, Env, Frame
from textcompose.core.runtime.frame import Fn as _tc_Fn
from textcompose.nodes.blocks import H1, Doc, Map, Paragraph, Quote, Section, Table
from textcompose.nodes.blocks import Native as _tc_Native
from textcompose.nodes.blocks import Row as _tc_Row
from textcompose.nodes.control import For, If, Switch
from textcompose.nodes.inline import Bold, Code, Field, Italic, Link, Md, Opt, Text
from textcompose.nodes.inline import Mention as _tc_Mention
from textcompose.nodes.inline import TelegramHTML as TelegramHTMLNode
from textcompose.targets.gfm import GitHubFlavoredMarkdown
from textcompose.targets.plain import Plain
from textcompose.targets.telegram import Span, TelegramNode
from textcompose.targets.telegram.html import TelegramHTML
from textcompose.targets.telegram_rich import TELEGRAM_RICH_POLICY, RichBlock, TelegramRich

if TYPE_CHECKING:
    type _RendererReturn = str


def test_compile_returns_typed_reusable_renderer_and_caches_on_node() -> None:
    doc = Doc(
        H1("Welcome, ", Bold(D.user)),
        Paragraph("Score: ", Code(D.score)),
    )

    html_renderer = compile(doc, TelegramHTML, cache=True)
    assert isinstance(html_renderer, Renderer)
    assert html_renderer.parse_mode == "HTML"
    assert not html_renderer.is_constant

    # Compiling the same `Node` instance for the same format returns the cached `Renderer`
    assert compile(doc, TelegramHTML, cache=True) is html_renderer
    assert compile(doc, "html", cache=True) is html_renderer

    # Multiple renders reuse the compiled closure chain without re-walking the AST
    assert (
        html_renderer({"user": "<Alice>", "score": 42})
        == "<b>Welcome, <b>&lt;Alice&gt;</b></b>\n\nScore: <code>42</code>"
    )
    assert html_renderer({"user": "Bob", "score": 99}) == "<b>Welcome, <b>Bob</b></b>\n\nScore: <code>99</code>"

    rich_renderer = compile(doc, TelegramRich)
    assert rich_renderer.parse_mode is None
    msg = rich_renderer({"user": "Max", "score": 7})
    assert isinstance(msg, dict)
    assert len(msg["blocks"]) == 2


def test_cached_renderer_and_node_are_collected_together() -> None:
    class DynamicNode(Node[Inline]):
        def compile(self, compiler: Compiler) -> _tc_Fn:  # ty: ignore[incompatible-method-override]
            return lambda frame: "dynamic" if self is not None else ""

    node = DynamicNode()
    node_ref = weakref.ref(node)
    renderer = compile(node, Plain, cache=True)
    assert compile(node, Plain, cache=True) is renderer
    del node
    gc.collect()
    assert renderer({}) == "dynamic"
    assert node_ref() is not None
    del renderer
    gc.collect()
    assert node_ref() is None


@pytest.mark.parametrize("source", ["function", "data_rule", "interpolation"])
def test_live_node_is_compiled_for_each_render(source: str) -> None:
    compile_count = 0

    class CountingBold(Bold):
        def compile(self, compiler: Compiler, required_slots: dict[str, _tc_Fn]) -> _tc_Fn:  # ty: ignore[incompatible-method-override]
            nonlocal compile_count
            compile_count += 1
            return compiler.compile_renders(self, required_slots)

    @dataclass
    class Label:
        node: Node[Inline]

    class LabelHTML(TelegramHTML):
        @renders(Label)
        def label(self, value: Label) -> Node[Inline]:
            return value.node

    def get_node(data: dict[str, Label]) -> Node[Inline]:
        return data["label"].node

    if source == "data_rule":
        renderer = compile(Text(D.label), LabelHTML)
    elif source == "interpolation":
        renderer = compile(t"{get_node:>10}", TelegramHTML)
    else:
        renderer = compile(Text(get_node), TelegramHTML)

    first = Label(CountingBold(D.name))
    second = Label(CountingBold("other"))
    assert renderer({"label": first, "name": "<Ada>"}) == "<b>&lt;Ada&gt;</b>"
    assert renderer({"label": second}) == "<b>other</b>"
    assert renderer({"label": first, "name": "Grace"}) == "<b>Grace</b>"
    assert compile_count == 3


def test_live_node_is_not_retained_after_render() -> None:
    first = Bold("first")
    first_ref = weakref.ref(first)
    renderer = compile(Text(D.node), TelegramHTML)
    assert renderer({"node": first}) == "<b>first</b>"
    del first
    assert first_ref() is None


def test_live_node_mutations_are_visible_on_repeated_renderer_calls() -> None:
    node = Bold("old")
    renderer = compile(Text(D.node), TelegramHTML)
    assert renderer({"node": node}) == "<b>old</b>"
    node.__dict__["content"] = ("new",)
    assert renderer({"node": node}) == "<b>new</b>"


def test_reentrant_live_node_render_has_independent_compiled_state() -> None:
    class ReentrantNode(Node[Inline]):
        def compile(self, compiler: Compiler) -> _tc_Fn:  # ty: ignore[incompatible-method-override]
            active = False

            def evaluate(frame):
                nonlocal active
                assert not active
                active = True
                try:
                    if callback := frame.data.get("callback"):
                        return callback()
                    return frame.data["name"]
                finally:
                    active = False

            return evaluate

    node = ReentrantNode()
    renderer = compile(Text(lambda: node))
    assert renderer({"callback": lambda: renderer({"name": "nested"})}) == "nested"
    assert renderer({"name": "again"}) == "again"


def test_concurrent_live_node_renders_have_independent_compiled_state() -> None:
    class ConcurrentNode(Node[Inline]):
        def compile(self, compiler: Compiler) -> _tc_Fn:  # ty: ignore[incompatible-method-override]
            active = False

            def evaluate(frame):
                nonlocal active
                assert not active
                active = True
                try:
                    if barrier := frame.data.get("barrier"):
                        barrier.wait(timeout=5)
                    return frame.data["name"]
                finally:
                    active = False

            return evaluate

    node = ConcurrentNode()
    renderer = compile(Text(lambda: node))
    assert renderer({"name": "warmup"}) == "warmup"
    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(renderer, {"name": "one", "barrier": barrier})
        second = pool.submit(renderer, {"name": "two", "barrier": barrier})
        assert first.result() == "one"
        assert second.result() == "two"


def test_cloned_container_does_not_reuse_original_renderer() -> None:
    empty = Doc()
    original_renderer = compile(empty, Plain, cache=True)
    filled = empty[Paragraph("Hello")]
    assert compile(empty, Plain, cache=True) is original_renderer
    assert compile(filled, Plain, cache=True) is not original_renderer
    assert filled.render() == "Hello"


@pytest.mark.parametrize("with_slot_first", [False, True])
def test_renderer_env_is_not_overridden_by_undeclared_slots(with_slot_first: bool) -> None:
    class Dynamic(Node[Inline]):
        def __init__(self, supply_slot: bool) -> None:
            super().__init__()
            self.supply_slot = supply_slot

        def compile(self, compiler: Compiler) -> _tc_Fn:  # ty: ignore[incompatible-method-override]
            slots: dict[str, _tc_Fn] = {"env": Const("slot")} if self.supply_slot else {}
            return compiler.compile_renders(self, slots)

    class DynamicPlain(Plain):
        @renders(Dynamic)
        def render_dynamic(self, env: str | Env) -> str:
            return env if isinstance(env, str) else env.tag

    for supply_slot in (with_slot_first, not with_slot_first):
        if supply_slot:
            with pytest.raises(ComposeError, match="undeclared slot"):
                compile(Dynamic(supply_slot), DynamicPlain)
        else:
            renderer = compile(Dynamic(supply_slot), DynamicPlain)
            assert renderer(tag="frame") == "frame"


def test_unresolved_return_annotation_preserves_option_binding() -> None:
    class Style(Option[Bold]):
        pass

    class StyledPlain(Plain):
        @renders(Bold)
        def render_bold(self, style: Style | None, content: str) -> _RendererReturn:
            return content.upper() if style is not None else content

    assert compile(Bold("mixed") @ Style(), StyledPlain)() == "MIXED"


@pytest.mark.parametrize(
    ("view", "outer", "inner", "expected_outer", "expected_inner"),
    [
        (Field("Label", D.value), {"value": "outer"}, {"value": "inner"}, "Label: outer", "Label: inner"),
        (Map(D.coords), {"coords": (1, 2)}, {"coords": (3, 4)}, "1.0, 2.0", "3.0, 4.0"),
    ],
)
def test_runtime_slots_are_local_to_each_render(
    view: Node[Any], outer: dict[str, Any], inner: dict[str, Any], expected_outer: str, expected_inner: str
) -> None:
    class BeforeContent(Option[Any]):
        pass

    before_content = BeforeContent()

    class ReentrantPlain(Plain):
        @resolves(BeforeContent)
        def resolve_hook(self, option: BeforeContent) -> _tc_Fn:
            def evaluate(frame: Frame) -> None:
                if callback := frame.data.get("callback"):
                    callback()

            return evaluate

        @renders(Code)
        def render_code(self, hook: BeforeContent = before_content, content: str = "") -> str:
            return content

        @renders(Map)
        def render_custom_map(self, hook: BeforeContent = before_content, coords: tuple[float, float] = (0, 0)) -> str:
            return f"{coords[0]}, {coords[1]}"

    renderer = compile(view, ReentrantPlain)
    nested: list[str] = []
    assert renderer({**outer, "callback": lambda: nested.append(renderer(inner))}) == expected_outer
    assert nested == [expected_inner]


def test_constant_folding_evaluates_renders_and_escaping_at_compile_time() -> None:
    render_calls = 0

    class CountingHTML(TelegramHTML):
        @renders(Bold)
        def render_bold(self, content: TelegramNode) -> TelegramNode:
            nonlocal render_calls
            render_calls += 1
            return super().render_bold(content)

    static_doc = Doc(
        H1("Static <Header>"),
        Paragraph("Price & Tax: ", Bold("100 < 200")),
        If(True, Bold("Always shown"), Bold("Eliminated branch")),
        Switch("a", {"a": Bold("Matched case"), "b": Bold("Skipped case")}),
    )

    renderer = compile(static_doc, CountingHTML())
    assert renderer.is_constant
    assert isinstance(renderer.root_fn, Const)

    # All surviving constant `@renders(Bold)` calls happened ONCE during `compile(...)`!
    calls_at_compile = render_calls
    assert calls_at_compile == 3  # "100 < 200", "Always shown", "Matched case" (dead branches aren't invoked!)

    # Rendering 50 times performs ZERO `@renders` invocations or string escaping at runtime!
    for _ in range(50):
        out = renderer()
        assert out == (
            "<b>Static &lt;Header&gt;</b>\n\n"
            "Price &amp; Tax: <b>100 &lt; 200</b>\n\n"
            "<b>Always shown</b>\n\n"
            "<b>Matched case</b>"
        )
    assert render_calls == calls_at_compile


def test_data_rules_on_constants_fold_at_compile_time_unless_using_env() -> None:
    pure_calls = 0
    env_calls = 0

    class CurrencyHTML(TelegramHTML):
        @renders(Decimal)
        def _dec(self, v: Decimal) -> str:
            nonlocal pure_calls
            pure_calls += 1
            return f"${v:.2f}"

    r_pure = compile(Bold(Decimal("19.9")), CurrencyHTML())
    assert r_pure.is_constant
    assert pure_calls == 1
    assert r_pure() == "<b>$19.90</b>"
    assert r_pure() == "<b>$19.90</b>"
    assert pure_calls == 1

    # When a data rule requests `env`, it is NOT constant-folded so per-render `env` works!
    class EnvCurrencyHTML(TelegramHTML):
        @renders(Decimal)
        def _dec(self, v: Decimal, env: Any) -> str:
            nonlocal env_calls
            env_calls += 1
            sym = getattr(env, "currency", "$")
            return f"{sym}{v:.2f}"

    r_env = compile(Bold(Decimal("19.9")), EnvCurrencyHTML())
    assert not r_env.is_constant
    assert env_calls == 0
    assert r_env(currency="€") == "<b>€19.90</b>"
    assert r_env(currency="£") == "<b>£19.90</b>"
    assert env_calls == 2


def test_validation_and_errors_happen_at_compile_time_before_any_render() -> None:
    # 1. Block inside Inline slot fails at `compile(...)`
    bad_kind: Any = Paragraph("block")
    with pytest.raises(ComposeError, match="Paragraph has kind Block"):
        compile(Bold(bad_kind), TelegramHTML)

    # 2. Policy nesting violation fails at `compile(...)`
    with pytest.raises(NestingError):
        compile(Code(Bold("nested")), TelegramRich, policy=TELEGRAM_RICH_POLICY)

    # 3. Invalid callable parameter name fails at `compile(...)`
    with pytest.raises(ComposeError, match="unknown parameter 'wrong'"):
        compile(Text(lambda wrong: wrong), Plain)

    # 4. Async function fails at `compile(...)`
    async def _async_val(data: Any) -> str:
        return "x"

    with pytest.raises(ComposeError, match="async functions are not supported"):
        compile(Text(_async_val), Plain)

    # 5. Node in parameter position fails at `compile(...)`
    bad_url: Any = Bold("url")
    with pytest.raises(ComposeError, match="Node cannot be used as a raw condition or parameter"):
        compile(Link("click", url=bad_url), TelegramHTML)

    # 6. Incompatible `Native` model fails at `compile(...)`
    with pytest.raises(ComposeError, match="not compatible with format TelegramHTML"):
        compile(_tc_Native(RichBlock, type="divider"), TelegramHTML)

    # 7. Unknown `@renders` slot parameter fails at `compile(...)`
    class BadFormat(Plain):
        @renders(Bold)
        def _bad(self, content: str, typo_slot: str) -> str:
            return f"{content}{typo_slot}"

    with pytest.raises(ComposeError, match="unknown parameter\\(s\\) typo_slot"):
        compile(Bold("hi"), BadFormat)

    # 8. Static constant exceeding format limit fails at `compile(...)`
    with pytest.raises(LimitError):
        compile(
            Paragraph("x" * 32_001),
            TelegramRich,
            policy=replace(TELEGRAM_RICH_POLICY, limit_mode="strict"),
        )


def test_unused_parameter_slot_is_not_compiled_or_evaluated_at_render() -> None:
    # `Plain._link` uses both `content` and `url`, whereas `Plain._mention` ONLY requests `content` (ignores `user_id`)!
    exploded = False

    def _boom(data: Any) -> int:
        nonlocal exploded
        exploded = True
        raise RuntimeError("user_id should never be evaluated in Plain!")

    r = compile(_tc_Mention("Alice", identifier=_boom), Plain)
    assert r({}) == "Alice"
    assert not exploded


def test_inline_html_and_md_parsers_compile_once_for_static_strings() -> None:
    view = Doc(
        TelegramHTMLNode("<b>Static &amp; <i>parsed</i></b>"),
        Md("Check **bold** and `code < 1`"),
    )
    r = compile(view, TelegramRich)
    assert r.is_constant
    msg = r()
    assert msg == {
        "blocks": [
            {
                "type": "paragraph",
                "text": {"type": "bold", "text": ["Static & ", {"type": "italic", "text": "parsed"}]},
            },
            {
                "type": "paragraph",
                "text": [
                    "Check ",
                    {"type": "bold", "text": "bold"},
                    " and ",
                    {"type": "code", "text": "code < 1"},
                ],
            },
        ]
    }


def test_complex_dynamic_tree_renders_identically_after_compilation() -> None:
    doc = Doc(
        Section("Order", open=True)[
            Field("ID", D.order_id),
            Field("Tags", D.tags, code=False),
            Opt("Note: ", Italic(D.note)),
        ],
        Quote(expandable=True, credit=D.author)[For(D.lines)[L.index + 1, ") ", Bold(L.item)],],
        Table(headers=("Item", "Qty"), align=("left", "right"))[_tc_Row("Keyboard", D.qty),],
    )

    r_md = compile(doc, GitHubFlavoredMarkdown)
    r_html = compile(doc, TelegramHTML)
    r_rich = compile(doc, TelegramRich)

    d1 = {
        "order_id": "ORD-1",
        "tags": ["fast", "vip", "fast"],
        "note": None,
        "author": "System",
        "lines": ["Packed", "Shipped"],
        "qty": 2,
    }
    d2 = {
        "order_id": None,
        "tags": [],
        "note": None,
        "author": None,
        "lines": [],
        "qty": 5,
    }

    md1 = r_md(d1)
    assert "<details open>" in md1
    assert "**ID:** `ORD-1`" in md1
    assert "**Tags:** fast, vip" in md1
    assert "Note:" not in md1
    assert "> 1\\) **Packed**" in md1

    # When Section and Quote bodies are completely empty (`d2`), both disappear cleanly!
    html2 = r_html(d2)
    assert "Order" not in html2
    assert "blockquote" not in html2
    assert "Keyboard" in html2

    rich1 = r_rich(d1)
    assert len(rich1["blocks"]) == 3


# --- Extensibility Tests: Writing Add-ons WITHOUT touching `Compiler`, AND WITH `Compiler.map` ---


def test_addon_style_1_declarative_node_without_compiler() -> None:
    """1. Declarative custom node: only `__init__` + `@renders` — zero compiler code needed, auto constant-folds!"""

    class SpoilerBadge(Node[Inline]):
        def __init__(self, *content: Content[Inline], prefix: Lazy[str] = "!") -> None:
            super().__init__()
            self.content = content
            self.prefix = prefix

        @renders(Plain)
        def _plain(self, content: str, prefix: str) -> str:
            return f"[{prefix}] {content}"

        @renders(TelegramHTML)
        def _html(self, content: TelegramNode, prefix: str) -> TelegramNode:
            shown = content if content is not None else "None"
            return [Span("bold", f"[{prefix}]"), " ", Span("spoiler", shown)]

    r_const = compile(SpoilerBadge("secret", prefix="<warn>"), TelegramHTML)
    assert r_const.is_constant
    assert r_const() == "<b>[&lt;warn&gt;]</b> <tg-spoiler>secret</tg-spoiler>"

    r_dyn = compile(SpoilerBadge(D.msg, prefix=D.pfx), TelegramHTML)
    assert not r_dyn.is_constant
    assert r_dyn({"msg": "a&b", "pfx": "!"}) == "<b>[!]</b> <tg-spoiler>a&amp;b</tg-spoiler>"
    assert r_dyn({"msg": "", "pfx": "!"}) == "<b>[!]</b> <tg-spoiler>None</tg-spoiler>"


def test_addon_style_3_compiler_map_pure_function_with_auto_escaping_and_folding() -> None:
    """3. Computed custom node using `compiler.map(fn, *values)` — auto-escapes output and constant-folds!"""

    class ProgressBar(Node[Inline]):
        def __init__(
            self,
            current: Lazy[int],
            total: Lazy[int],
            *,
            width: Lazy[int] = 5,
            when: Lazy[bool] | None = None,
        ) -> None:
            super().__init__(when=when)
            self.current = current
            self.total = total
            self.width = width

        def compile(self, compiler: Compiler) -> _tc_Fn:  # ty: ignore[incompatible-method-override]
            return compiler.map(self._draw, self.current, self.total, self.width)

        @staticmethod
        def _draw(current: int, total: int, width: int) -> str:
            filled = round(width * current / total) if total else 0
            return f"<{'#' * filled}{'-' * (width - filled)}> {current}/{total}"

    # All constants -> folded at compile time AND HTML-escaped automatically!
    r_static = compile(ProgressBar(3, 5, width=5), TelegramHTML)
    assert r_static.is_constant
    assert r_static() == "&lt;###--&gt; 3/5"

    # Dynamic inputs -> evaluated per render; `None` input suppresses output automatically
    r_dyn = compile(ProgressBar(D.done, D.total, width=4), TelegramHTML)
    assert not r_dyn.is_constant
    assert r_dyn({"done": 2, "total": 4}) == "&lt;##--&gt; 2/4"
    assert r_dyn({"done": None, "total": 4}) == ""


def test_compiler_map_preserves_live_node_returned_from_constant_inputs() -> None:
    class Greeting(Node[Inline]):
        def compile(self, compiler: Compiler) -> _tc_Fn:  # ty: ignore[incompatible-method-override]
            return compiler.map(lambda: Bold(D.name))

    renderer = compile(Greeting(), TelegramHTML)

    assert not renderer.is_constant
    assert renderer({"name": "Ada"}) == "<b>Ada</b>"
    assert renderer({"name": "Grace"}) == "<b>Grace</b>"


def test_addon_style_4_custom_resolves_compiled() -> None:
    """Custom resolvers compile once and resolve data on each render."""

    @dataclass
    class RuntimeLookup:
        key: str

    @dataclass
    class CompiledLookup:
        key: str

    compile_hook_calls = 0

    class ExtPlain(Plain):
        @resolves(RuntimeLookup)
        def _rt(self, expr: RuntimeLookup) -> _tc_Fn:
            return lambda frame: frame.data.get(expr.key)

        # Compile-time style (called ONCE during `compile(...)`, returns `Fn`!)
        @resolves(CompiledLookup)
        def _ct(self, expr: CompiledLookup) -> _tc_Fn:
            nonlocal compile_hook_calls
            compile_hook_calls += 1
            k = expr.key
            return lambda frame: frame.data.get(k)

    rt_expr: Any = RuntimeLookup("a")
    ct_expr: Any = CompiledLookup("b")
    r = compile(Text(rt_expr, "-", ct_expr), ExtPlain())
    assert compile_hook_calls == 1

    assert r({"a": "1", "b": "2"}) == "1-2"
    assert r({"a": "X", "b": "Y"}) == "X-Y"
    # Compile-time `@resolves` was NEVER called again during renders!
    assert compile_hook_calls == 1


def test_conditions_do_not_evaluate_the_unselected_dynamic_branch() -> None:
    calls: list[str] = []

    def yes(env: Any) -> str:
        calls.append("yes")
        return env.locale

    def no() -> str:
        calls.append("no")
        return "no"

    renderer = compile(Paragraph("Result: ", If(D.active, yes, no), "!"), TelegramHTML)
    assert renderer({"active": True}, locale="ru", draft=True) == "Result: ru!"
    assert calls == ["yes"]
    calls.clear()
    assert renderer({"active": False}, locale="en") == "Result: no!"
    assert calls == ["no"]


def test_constant_if_skips_dead_branch_but_when_validates_body() -> None:
    block: Any = Paragraph("block inside inline")
    invalid = Bold(block)
    assert compile(If(False, invalid, "visible"))() == "visible"
    with pytest.raises(ComposeError, match="Inline"):
        compile(Bold(block, when=False))


def test_dynamic_inline_join_skips_separator_when_fewer_than_two_items() -> None:
    from textcompose.nodes.inline import Join

    sep_calls = 0

    def get_sep() -> Any:
        nonlocal sep_calls
        sep_calls += 1
        return 0

    assert compile(Join(get_sep)).is_constant
    assert compile(Join(get_sep, None, "")).is_constant
    assert compile(Join(get_sep, "only")).is_constant
    assert compile(Join(get_sep, "only"))() == "only"
    assert sep_calls == 0

    dyn = compile(Join(get_sep, D.a, D.b))
    assert dyn({"a": "one", "b": None}) == "one"
    assert sep_calls == 0
    assert dyn({"a": "one", "b": "two"}) == "one0two"
    assert sep_calls == 1
    assert compile(Join(0, "one", "two"))() == "one0two"
