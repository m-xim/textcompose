from dataclasses import dataclass
from decimal import Decimal
from enum import Enum, IntEnum, StrEnum
from string.templatelib import Template
from typing import Any

import pytest
from magic_filter import MagicFilter

from textcompose import D, render
from textcompose import compile as compile_view
from textcompose.core.compiler import Compiler
from textcompose.core.errors import ComposeError, RenderError
from textcompose.core.node import Content, Inline, Lazy, Node
from textcompose.core.registry import renders, resolves
from textcompose.nodes.inline import Bold, Link, Md, Text, Tr
from textcompose.nodes.inline import TelegramHTML as TelegramHTMLNode
from textcompose.nodes.inline.template import Format as _tc_Format
from textcompose.targets.plain import Plain
from textcompose.targets.telegram import Span
from textcompose.targets.telegram.html import TelegramHTML
from textcompose.targets.telegram.html import TelegramHTML as _tc_HTML


def test_magic_filter_works_on_dicts_and_objects() -> None:
    @dataclass
    class Profile:
        city: str

    view = Text("Hi ", D.user.name, " from ", D.profile.city, " #", D.tags[0], D.missing.deep)
    data = {"user": {"name": "<Alice>"}, "profile": Profile(city="Amsterdam"), "tags": ["py"]}
    assert render(view, data, target=Plain) == "Hi <Alice> from Amsterdam #py"
    assert render(view, data, target=TelegramHTML) == "Hi &lt;Alice&gt; from Amsterdam #py"


def test_compiled_dynamic_values_preserve_formatting_and_type_dispatch() -> None:
    class EscapingHTML(TelegramHTML):
        def escape(self, text: str) -> str:
            return f"[{super().escape(text)}]" if text else ""

    class StringSubclass(str):
        pass

    class SpecialString(str):
        def __html__(self) -> str:
            return "<b>trusted</b>"

    compiled = compile_view(Text(D.value), EscapingHTML)
    assert compiled({"value": "<Ada>"}) == "[&lt;Ada&gt;]"
    assert compiled({"value": ""}) == ""
    assert compiled({"value": None}) == ""
    assert compiled({"value": 0}) == "[0]"
    assert compiled({"value": StringSubclass("<Ada>")}) == "[&lt;Ada&gt;]"
    assert compiled({"value": SpecialString("ignored")}) == "<b>trusted</b>"
    assert compiled({"value": Bold("<Ada>")}) == "<b>[&lt;Ada&gt;]</b>"


def test_dynamic_data_rule_result_is_formatted_without_applying_rules_twice() -> None:
    calls = []

    class RulePlain(Plain):
        @renders(int)
        def number(self, value: int) -> int:
            calls.append(value)
            return value + 1

    compiled = compile_view(Text(D.value), RulePlain)
    assert compiled({"value": 3}) == "4"
    assert calls == [3]


def test_magic_filter_dict_methods_not_leaked_on_missing_keys() -> None:
    # `D.items` on a dict without an `"items"` key must return `None`, NOT `<built-in method items of dict>`!
    assert render(Text(D.items), {"other": 1}, target=Plain) == ""
    assert render(Text(D.items), {"items": "ok"}, target=Plain) == "ok"


def test_magic_filter_comparisons_work_on_dicts() -> None:
    from textcompose.nodes.control import If

    view = If(D.total > 100, "VIP", "regular")
    assert render(view, {"total": 150}) == "VIP"
    assert render(view, {"total": 50}) == "regular"


def test_missing_filter_values_follow_magic_filter_rejection() -> None:
    from textcompose.nodes.control import If

    assert render(If(D.total > 100, "VIP", "regular"), {}) == "regular"
    assert render(If(D.total > D.minimum, "VIP", "regular"), {"minimum": 100}) == "regular"
    assert render(Text((D.total > 100) | "unknown"), {}) == "unknown"
    assert render(Text(D.total == None), {"total": None}) == "True"
    assert render(Text(D.total == None), {}) == ""
    with pytest.raises(RenderError):
        render(Text(D.total > 100), {"total": None})


def test_magic_filter_function_resolves_filter_arguments_in_frame() -> None:
    formatter: Any = lambda y, x, *, suffix: f"{x}:{y}:{suffix}"
    expression = D.x.func(formatter, D.y, suffix=D.z)
    assert render(Text(expression), {"x": "a", "y": "b", "z": "c"}) == "a:b:c"


def test_magic_filter_delegates_standard_operations_and_rejection() -> None:
    from types import SimpleNamespace

    from magic_filter import F as native_f

    from textcompose.core.runtime.frame import Frame

    compare: Any = lambda minimum, value: value > minimum
    expressions = (
        (native_f.data.missing > 3, native_f.missing > 3),
        (~native_f.data.missing, ~native_f.missing),
        (native_f.data.value + 2, native_f.value + 2),
        (native_f.data.value > native_f.data.minimum, native_f.value > native_f.minimum),
        (native_f.data.value.func(compare, native_f.data.minimum), native_f.value.func(compare, native_f.minimum)),
        (native_f.data.values[...].value > 1, native_f.values[...].value > 1),
    )
    data = SimpleNamespace(value=4, minimum=2, values=[SimpleNamespace(value=0), SimpleNamespace(value=3)])
    for frame_expr, data_expr in expressions:
        assert frame_expr.resolve(Frame(data=data)) == data_expr.resolve(data)


def test_magic_filter_nested_collection_filters_use_mapping_items() -> None:
    import textcompose as tc
    from textcompose.core.runtime.frame import Frame

    items = [{"active": True, "score": 3, "limit": 2}, {"active": False, "score": 1, "limit": 2}]
    frame = Frame(data={"users": items, "threshold": 2})
    assert D.users.extract(tc.C.active).resolve(frame) == items[:1]
    assert D.users[0][tc.C.active].score.resolve(frame) == 3
    assert (D.users[...].score > tc.C.limit).resolve(frame) is True
    assert (D.users[:].score > tc.C.limit).resolve(frame) is False
    greater: Any = lambda threshold, score: score > threshold
    # Collection-mode filters resolve operands against each item. Keep the
    # threshold on each item so this exercises func() with valid item data.
    assert D.users[...].score.func(greater, tc.C.limit).resolve(frame) is True


def test_magic_filter_nested_render_restores_outer_frame() -> None:
    import textcompose as tc

    inner = tc.compile(Text(D.x + D.y))

    def nested(value: int) -> int:
        assert inner({"x": 1, "y": 2}) == "3"
        return value

    expression = D.x.func(nested) + D.y
    outer = tc.compile(Text(expression))
    assert outer({"x": 10, "y": 20}) == "30"
    assert outer({"x": 7, "y": 8}) == "15"


def test_magic_filter_concurrent_renders_keep_operand_frames_separate() -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    barrier = Barrier(2)

    def synchronize(value: int) -> int:
        barrier.wait(timeout=5)
        return value

    renderer = compile_view(Text(D.x.func(synchronize) + D.y))
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(renderer, {"x": 1, "y": 10})
        second = executor.submit(renderer, {"x": 2, "y": 20})
        assert (first.result(), second.result()) == ("11", "22")


def test_magic_filter_native_operations_reject_invalid_values() -> None:
    assert render(Text(D.value.len()), {"value": 123}) == ""
    assert render(Text(D.value.len()), {"value": [1, 2]}) == "2"
    assert render(Text(D.values[3]), {"values": [1]}) == ""


def test_magic_filter_collection_modes_use_mapping_attributes() -> None:
    from magic_filter import F as external_f

    data = {"users": [{"name": "Ada"}, {"name": "Ada"}]}
    assert render(Text(D.users[:].name == "Ada"), data) == "True"
    assert render(Text(external_f.data["users"][...]["name"] == "Ada"), data) == "True"
    assert render(Text(D.users[:].name == "Ada"), {"users": [{"other": 1}]}) == "False"


def test_magic_filter_previously_resolved_chain_is_rebound_for_rendering() -> None:
    from magic_filter import F as external_f

    value = external_f.data["user"]["names"][0]
    assert value.resolve(object()) is None
    assert render(Text(value), {"user": {"names": ["Ada"]}}) == "Ada"


def test_magic_filter_tail_operator_rewriting() -> None:
    # `D.name + Bold("!")` is captured by MagicFilter.__add__, and rewritten into `Group`
    view_add = D.name + Bold("!")
    assert render(view_add, {"name": "Bob"}, target=TelegramHTML) == "Bob<b>!</b>"

    # `D.nick | Bold("anon")` is rewritten into `Or`
    view_or = D.nick | Bold("anon")
    assert render(view_or, {"nick": None}, target=TelegramHTML) == "<b>anon</b>"
    assert render(view_or, {"nick": "neo"}, target=TelegramHTML) == "neo"

    # `D.a | D.b | "guest"` string fallback works without TypeError
    view_str_or = Text(D.a | D.b | "guest")
    assert render(view_str_or, {"a": "", "b": None}) == "guest"
    assert render(view_str_or, {"a": "", "b": "root"}) == "root"

    # Node inside comparison raises ComposeError
    bad_cmp = Text(D.x == Bold("a"))
    with pytest.raises(ComposeError, match="cannot be used"):
        render(bad_cmp, {"x": "a"})


def test_callable_expressions_and_validation() -> None:
    view = Text(lambda data, env: f"{data['x']}-{env.locale}")
    assert render(view, {"x": 7}, locale="ru") == "7-ru"

    with pytest.raises(ComposeError, match="unknown parameter 'user'"):
        render(Text(lambda user: user), {"user": "a"})

    async def bad_async(data: dict[str, int]) -> int:
        return data["x"]

    with pytest.raises(ComposeError, match="async functions are not supported"):
        render(Text(bad_async), {"x": 1})


def test_python_314_tstrings_interpolation_and_escaping() -> None:
    price_expr = D.price
    name_node = Bold(D.name)
    tpl = t"Item: {name_node} <{price_expr:.2f}> [{D.tag!r}]"
    data = {"name": "Tea & Honey", "price": 12.5, "tag": "bio"}
    assert render(tpl, data, target=TelegramHTML) == "Item: <b>Tea &amp; Honey</b> &lt;12.50&gt; [&#x27;bio&#x27;]" or (
        render(tpl, data, target=TelegramHTML) == "Item: <b>Tea &amp; Honey</b> &lt;12.50&gt; ['bio']"
    )
    assert render(tpl, data, target=Plain) == "Item: Tea & Honey <12.50> ['bio']"


def test_tstring_conversion_preserves_live_node_from_resolver() -> None:
    expr = D.name + Bold("!")
    assert render(t"{expr!r}", {"name": "Ada"}, target=TelegramHTML) == "Ada<b>!</b>"
    assert render(t"{expr:>12}", {"name": "Grace"}, target=TelegramHTML) == "Grace<b>!</b>"


def test_addition_preserves_text_renderer_on_explicit_text() -> None:
    class CustomPlain(Plain):
        @renders(Text)
        def custom_text(self, content: str) -> str:
            return f"[{content}]"

    assert render(Text("a") + "b", target=CustomPlain) == "[a]b"


def test_builtin_tstring_uses_resolver_inside_a_node() -> None:
    class CustomHTML(TelegramHTML):
        @resolves(Template)
        def custom_template(self, template: Template, compiler: Compiler) -> Any:
            if template.interpolations:
                return compiler.compile_tstring(template)
            return Span("bold", "resolved")

    template = t"original"
    assert render(template, target=CustomHTML) == "<b>resolved</b>"
    assert render(Text("Prefix: ", template), target=CustomHTML) == "Prefix: <b>resolved</b>"
    assert render(t"Prefix: {template}", target=CustomHTML) == "Prefix: <b>resolved</b>"


def test_markup_parsers_resolve_dynamic_sources() -> None:
    class CustomHTML(TelegramHTML):
        @resolves(MagicFilter)
        def custom_source(self, value: MagicFilter) -> str:
            return "<b>HTML</b>" if value is html_source else "**Markdown**"

    html_source, md_source = D.html, D.md
    assert (
        render(Text(TelegramHTMLNode(html_source), "/", Md(md_source)), target=CustomHTML)
        == "<b>HTML</b>/<b>Markdown</b>"
    )


def test_literal_markup_is_parsed_once_across_formats(monkeypatch: pytest.MonkeyPatch) -> None:
    from textcompose.nodes.inline._internal import parsing

    parse = parsing.parse_inline_md
    sources: list[str] = []

    def record_parse(source: str) -> Node[Inline]:
        sources.append(source)
        return parse(source)

    monkeypatch.setattr(parsing, "parse_inline_md", record_parse)
    view = Md("**Hello**")

    assert render(view, target=TelegramHTML) == "<b>Hello</b>"
    assert render(view, target=Plain) == "Hello"
    assert sources == ["**Hello**"]


def test_translation_uses_registered_render_handler() -> None:
    class CustomPlain(Plain):
        @renders(Tr)
        def custom_translation(self, key: str, params: dict[str, str]) -> str:
            return f"[{key}, {params['name']}]"

    def translate(key: str, *, name: str) -> str:
        return f"{key}, {name}"

    assert render(Tr("Hello", name=D.name), {"name": "Ada"}, target=CustomPlain, i18n=translate) == "[Hello, Ada]"


def test_filter_operand_uses_registered_resolver() -> None:
    class Threshold(MagicFilter):
        pass

    class CustomPlain(Plain):
        @resolves(Threshold)
        def resolve_threshold(self, value: Threshold) -> int:
            return 10

    assert render(Text(D.count + Threshold()), {"count": 9}, target=CustomPlain) == "19"


def test_constant_data_rule_can_return_a_live_node() -> None:
    class PersonLabel:
        pass

    class LabelHTML(TelegramHTML):
        @renders(PersonLabel)
        def render_label(self, value: PersonLabel) -> Node[Inline]:
            return Bold(D.name)

    label: Any = PersonLabel()
    view = Text("Name: ", label)
    assert render(view, {"name": "<Ada>"}, target=LabelHTML) == "Name: <b>&lt;Ada&gt;</b>"
    assert render(view, {"name": "Grace"}, target=LabelHTML) == "Name: <b>Grace</b>"


def test_custom_resolves_handler_in_format_subclass() -> None:
    @dataclass
    class EnvVar:
        key: str

    class MyPlain(Plain):
        @resolves(EnvVar)
        def _env_var(self, node: EnvVar):
            return lambda frame: getattr(frame.env, node.key, "")

    env_expr: Any = EnvVar("host")
    assert render(Text("Host: ", env_expr), target=MyPlain, host="localhost") == "Host: localhost"


def test_resolver_rejects_legacy_runtime_signature() -> None:
    class Expression:
        pass

    class OldTarget(Plain):
        @resolves(Expression)
        def old_resolver(self, expr, engine, frame):
            return "unused"

    expr: Any = Expression()
    with pytest.raises(ComposeError, match="signature must take"):
        render(Text(expr), target=OldTarget)


def test_data_rules_priority_enums_bool_str_and_live_nodes() -> None:
    class Status(IntEnum):
        OK = 200

    class Color(StrEnum):
        RED = "red"

    class Percent(Decimal):
        pass

    @dataclass
    class User:
        id: int
        name: str

    class AppFormats:
        @renders(Decimal)
        def _dec(self, v: Decimal) -> str:
            return f"{v:,.2f}".replace(",", " ")

        @renders(Percent)
        def _pct(self, v: Percent) -> str:
            return f"{v:.1f}%"

        @renders(int)
        def _int(self, v: int) -> str:
            return f"#{v}"

        @renders(Enum)
        def _enum(self, v: Enum) -> str:
            return f"ENUM<{v.name}>"

        @renders(User)
        def _user(self, u: User) -> Node[Inline]:
            # Dynamic `Node` returned from a data rule renders live in any target format!
            return Link(u.name, url=f"tg://user?id={u.id}")

        @renders(object)
        def _fallback(self, v: object) -> str:
            return f"OBJ({v})"

    class AppHTML(AppFormats, TelegramHTML):
        pass

    class AppPlain(AppFormats, Plain):
        pass

    # 1. Decimal & subclass Percent priority
    assert render(Bold(D.amount), {"amount": Decimal("1234.5")}, target=AppHTML) == "<b>1 234.50</b>"
    assert render(Bold(D.pct), {"pct": Percent("12.34")}, target=AppHTML) == "<b>12.3%</b>"

    # 2. `bool` and `str` are NOT intercepted by `@renders(int)` or `@renders(object)`!
    assert render(Text(D.flag), {"flag": True}, target=AppPlain) == "True"
    assert render(Text(D.num), {"num": 42}, target=AppPlain) == "#42"
    assert render(Text("plain string"), target=AppPlain) == "plain string"

    # 3. `IntEnum` and `StrEnum` match `@renders(Enum)` BEFORE `int` / `str`!
    assert render(Text(D.st), {"st": Status.OK}, target=AppPlain) == "ENUM<OK>"
    assert render(Text(D.col), {"col": Color.RED}, target=AppPlain) == "ENUM<RED>"

    # 4. Data rule returning a `Node` (`Link`) renders natively in both HTML and Plain!
    u = User(id=7, name="<Ann>")
    assert render(Text(D.u), {"u": u}, target=AppHTML) == '<a href="tg://user?id=7">&lt;Ann&gt;</a>'
    assert render(Text(D.u), {"u": u}, target=AppPlain) == "<Ann> (tg://user?id=7)"


def test_lazy_str_parameter_applies_data_rules_while_int_param_does_not() -> None:
    class Tag(Node[Inline]):
        def __init__(self, *content: Content[Inline], label: Lazy[str], count: Lazy[int] = 1) -> None:
            super().__init__()
            self.content = content
            self.label = label
            self.count = count

        @renders(Plain)
        def _plain(self, content: str, label: str, count: int) -> str:
            return f"[{label} x{count}] {content}"

    class FmtPlain(Plain):
        @renders(Decimal)
        def _dec(self, v: Decimal) -> str:
            return f"${v:.2f}"

        @renders(int)
        def _int(self, v: int) -> str:
            return f"INT_{v}"

    # `label` is `Lazy[str]` -> Decimal rule applies! `count` is `Lazy[int]` -> stays raw `int` 3!
    out = render(Tag("item", label=D.price, count=3), {"price": Decimal("9.5")}, target=FmtPlain)
    assert out == "[$9.50 x3] item"


def test_markup_protocol_escaped_only_in_non_html_rejected() -> None:
    class TrustedHTML(str):
        def __html__(self) -> str:
            return self

    raw_html = TrustedHTML("<b>trusted</b>")
    assert render(Text("Prefix: ", raw_html), target=TelegramHTML) == "Prefix: <b>trusted</b>"
    with pytest.raises(RenderError, match="HTML-protocol value cannot be rendered in Plain"):
        render(Text(raw_html), target=Plain)


def test_format_widget_uses_current_data_and_escapes_html():
    import textcompose as tc

    view = _tc_Format("Hello, {name}! {count:02d}")
    renderer = tc.compile(view, target=_tc_HTML)
    assert renderer({"name": "<Alice>", "count": 3}) == "Hello, &lt;Alice&gt;! 03"
    assert renderer({"name": "Bob", "count": 12}) == "Hello, Bob! 12"
    assert tc.render(_tc_Format("{name}", when=tc.D.visible), {"visible": False}) == ""
