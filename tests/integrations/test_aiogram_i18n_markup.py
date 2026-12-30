from gettext import GNUTranslations
from typing import Any, cast

import pytest

aiogram_i18n = pytest.importorskip("aiogram_i18n")
from aiogram_i18n import I18nContext
from aiogram_i18n.cores.gnu_text_core import GNUTextCore
from aiogram_i18n.exceptions import KeyNotFoundError

from textcompose.core.errors import ComposeError
from textcompose.integrations.aiogram_i18n import AiogramI18n


class Catalog(GNUTranslations):
    def gettext(self, message):
        if message == "missing":
            raise KeyError(message)
        return {
            "hello": '<a href="{url}">{name}</a> {count:{width}d}',
            "broken": "{undefined}",
        }[message]


def make_adapter(core, locale="en") -> AiogramI18n:
    return AiogramI18n(I18nContext(locale=locale, core=core, manager=cast("Any", None), data={}))


def test_adapter_rejects_non_context():
    with pytest.raises(ComposeError, match="Expected an aiogram-i18n I18nContext"):
        AiogramI18n(cast("Any", object()))


def test_gettext_dynamic_fields_and_nested_specs():
    core = GNUTextCore(path=".", default_locale="en")
    core.locales["en"] = Catalog()
    params = {"url": 'a&b"', "name": "<Ada>", "count": 42, "width": 4}
    parts = list(make_adapter(core).get_markup_parts("hello", None, **params))
    assert parts == ['<a href="', ('a&b"', False), '">', ("<Ada>", False), "</a> ", ("  42", False)]
    assert params["name"] == "<Ada>"


def test_gettext_missing_semantics():
    core = GNUTextCore(path=".", default_locale="en")
    core.locales["en"] = Catalog()
    adapter = make_adapter(core)
    assert list(adapter.get_markup_parts("missing", None)) == ["missing"]
    core.raise_key_error = True
    with pytest.raises(KeyNotFoundError):
        list(adapter.get_markup_parts("missing", None))


def test_unknown_backend_rejected():
    class Unknown:
        def get_locale(self, locale):
            return locale

    with pytest.raises(ComposeError, match=r"does not provide get\(\)"):
        list(make_adapter(Unknown()).get_markup_parts("hello", None))


def test_fluent_compile_quote_preserves_selector_input():
    fc_bundle = pytest.importorskip("fluent_compiler.bundle")
    from aiogram_i18n.cores.fluent_compile_core import FluentCompileCore

    import textcompose as tc
    from textcompose import nodes as n
    from textcompose import targets as t

    ftl = """
hello = { $role ->
    [a-b] Selected <b>{ QUOTE($name, parse_mode: "HTML") }</b>
   *[other] Incorrect selection
    }
"""
    core = FluentCompileCore(path=".", default_locale="en", use_isolating=False)
    core.locales["en"] = fc_bundle.FluentBundle.from_string("en", ftl, functions=core.functions, use_isolating=False)
    adapter = make_adapter(core)
    view = n.TelegramHTML(n.Tr("hello", role="a-b", name="<Ada>"))

    assert tc.render(view, target=t.TelegramHTML, i18n=adapter) == "Selected <b>&lt;Ada&gt;</b>"


def test_fluent_compile_plain_tr_escapes_while_markup_parses():
    fc_bundle = pytest.importorskip("fluent_compiler.bundle")
    from aiogram_i18n.cores.fluent_compile_core import FluentCompileCore

    import textcompose as tc
    from textcompose import nodes as n
    from textcompose import targets as t

    core = FluentCompileCore(path=".", default_locale="en", use_isolating=False)
    core.locales["en"] = fc_bundle.FluentBundle.from_string(
        "en",
        'plain = Hello, { $name }\nhtml = <b>{ QUOTE($name, parse_mode: "HTML") }</b>',
        functions=core.functions,
        use_isolating=False,
    )
    adapter = make_adapter(core)
    assert tc.render(n.Tr("plain", name="<Ada>"), target=t.TelegramHTML, i18n=adapter) == "Hello, &lt;Ada&gt;"
    assert tc.render(n.TelegramHTML(n.Tr("html", name="<Ada>")), target=t.TelegramHTML, i18n=adapter) == (
        "<b>&lt;Ada&gt;</b>"
    )


def test_fluent_quote_markup_is_ready_for_multiple_targets():
    fc_bundle = pytest.importorskip("fluent_compiler.bundle")
    from aiogram.types import InputRichBlockParagraph, RichTextBold
    from aiogram_i18n.cores.fluent_compile_core import FluentCompileCore

    import textcompose as tc
    from textcompose import nodes as n
    from textcompose import targets as t
    from textcompose.targets.telegram_rich import TelegramRich

    ftl = """
html = { $role ->
    [admin] <b>{ QUOTE($name, parse_mode: "HTML") }</b>
   *[other] wrong
    }
md = { $role ->
    [admin] **{ QUOTE($name, parse_mode: "Markdown") }**
   *[other] wrong
    }
"""
    core = FluentCompileCore(path=".", default_locale="en", use_isolating=False)
    core.locales["en"] = fc_bundle.FluentBundle.from_string("en", ftl, functions=core.functions, use_isolating=False)
    adapter = make_adapter(core)
    data = {"role": "admin", "name": "<Ada>_*"}
    for parser, key in ((n.TelegramHTML, "html"), (n.TelegramMarkdownV2, "md")):
        view = parser(n.Tr(key, role=tc.D.role, name=tc.D.name))
        assert tc.render(view, data, target=t.Plain, i18n=adapter) == data["name"]
        assert tc.render(view, data, target=TelegramRich, i18n=adapter).blocks == [
            InputRichBlockParagraph(text=RichTextBold(text=data["name"]))
        ]
        assert tc.render(view, data, target=t.TelegramHTML, i18n=adapter) == "<b>&lt;Ada&gt;_*</b>"
        md = tc.render(view, data, target=t.TelegramMarkdownV2, i18n=adapter)
        assert md.startswith("*") and r"\>\_\*" in md


def test_fluent_quote_keeps_markup_injection_as_text():
    fc_bundle = pytest.importorskip("fluent_compiler.bundle")
    from aiogram.types import InputRichBlockParagraph, RichTextBold
    from aiogram_i18n.cores.fluent_compile_core import FluentCompileCore

    import textcompose as tc
    from textcompose import nodes as n
    from textcompose import targets as t
    from textcompose.targets.telegram_rich import TelegramRich

    core = FluentCompileCore(path=".", default_locale="en", use_isolating=False)
    core.locales["en"] = fc_bundle.FluentBundle.from_string(
        "en", 'safe = <b>{ QUOTE($name, parse_mode: "HTML") }</b>', functions=core.functions, use_isolating=False
    )
    view = n.TelegramHTML(n.Tr("safe", name=tc.D.name))
    value = "</b><i>INJECT</i>"
    adapter = make_adapter(core)

    assert tc.render(view, {"name": value}, target=t.TelegramHTML, i18n=adapter) == (
        "<b>&lt;/b&gt;&lt;i&gt;INJECT&lt;/i&gt;</b>"
    )
    assert tc.render(view, {"name": value}, target=t.TelegramMarkdownV2, i18n=adapter) == r"*</b\><i\>INJECT</i\>*"
    assert tc.render(view, {"name": value}, target=TelegramRich, i18n=adapter).blocks == [
        InputRichBlockParagraph(text=RichTextBold(text=value))
    ]


def test_gettext_end_to_end_and_direct_tr():
    from aiogram.types import InputRichBlockParagraph, RichTextUrl

    import textcompose as tc
    from textcompose import nodes as n
    from textcompose.targets.telegram_rich import TelegramRich

    core = GNUTextCore(path=".", default_locale="en")
    core.locales["en"] = Catalog()
    adapter = make_adapter(core)
    data = {"url": 'https://example.com/a?x=1&z=")*', "name": "<Ada>*", "count": 42, "width": 4}
    view = n.TelegramHTML(n.Tr("hello", url=tc.D.url, name=tc.D.name, count=tc.D.count, width=tc.D.width))
    result = tc.render(view, data, target=TelegramRich, i18n=adapter)
    assert result.blocks == [InputRichBlockParagraph(text=[RichTextUrl(text=data["name"], url=data["url"]), "   42"])]
    plain = tc.render(
        n.Tr("hello", url=tc.D.url, name=tc.D.name, count=tc.D.count, width=tc.D.width), data, i18n=adapter
    )
    assert plain == f'<a href="{data["url"]}">{data["name"]}</a>   42'


def test_fluent_runtime_quote_supports_parameterized_markup():
    fluent = pytest.importorskip("fluent.runtime")
    from aiogram.types import InputRichBlockParagraph, RichTextBold
    from aiogram_i18n.cores.fluent_runtime_core import FluentRuntimeCore

    import textcompose as tc
    from textcompose import nodes as n
    from textcompose import targets as t
    from textcompose.targets.telegram_rich import TelegramRich

    core = FluentRuntimeCore(path=".", default_locale="en", use_isolating=False)
    bundle = fluent.FluentBundle(["en"], use_isolating=False, functions=core.functions)
    bundle.add_resource(
        fluent.FluentResource('hello = <b>Hello, { QUOTE($name, parse_mode: "HTML") }</b>\nstatic = <b>Hello</b>')
    )
    core.locales["en"] = bundle
    adapter = make_adapter(core)
    view = n.TelegramHTML(n.Tr("hello", name=tc.D.name))
    data = {"name": "<Alice>"}
    assert tc.render(view, data, target=t.TelegramHTML, i18n=adapter) == "<b>Hello, &lt;Alice&gt;</b>"
    assert tc.render(view, data, target=TelegramRich, i18n=adapter).blocks == [
        InputRichBlockParagraph(text=RichTextBold(text="Hello, <Alice>"))
    ]


def test_aiogram_jinja_autoescape_supports_html_markup():
    pytest.importorskip("jinja2")
    from aiogram.types import InputRichBlockParagraph, RichTextBold
    from aiogram_i18n.cores.jinja2_core import Jinja2Core

    import textcompose as tc
    from textcompose import nodes as n
    from textcompose import targets as t
    from textcompose.targets.telegram_rich import TelegramRich

    core = Jinja2Core(path=".", default_locale="en")
    core.locales["en"] = {"hello": core.environment.from_string("Hello, <b>{{ name }}</b>!")}
    adapter = make_adapter(core)
    view = n.TelegramHTML(n.Tr("hello", name=tc.D.name))
    data = {"name": "<Ada>*"}
    assert tc.render(view, data, target=t.TelegramHTML, i18n=adapter) == "Hello, <b>&lt;Ada&gt;*</b>!"
    assert tc.render(view, data, target=TelegramRich, i18n=adapter).blocks == [
        InputRichBlockParagraph(text=["Hello, ", RichTextBold(text="<Ada>*"), "!"])
    ]


def test_fluent_numeric_selectors_are_preserved_while_number_is_rendered():
    fc_bundle = pytest.importorskip("fluent_compiler.bundle")
    from aiogram.types import InputRichBlockParagraph, RichTextBold
    from aiogram_i18n.cores.fluent_compile_core import FluentCompileCore

    import textcompose as tc
    from textcompose import nodes as n
    from textcompose.targets.telegram_rich import TelegramRich

    ftl = """number = { $count ->
    [1] One <b>{ $count }</b>
   *[other] Many <b>{ $count }</b>
    }"""
    core = FluentCompileCore(path=".", default_locale="en", use_isolating=False)
    core.locales["en"] = fc_bundle.FluentBundle.from_string("en", ftl, functions=core.functions, use_isolating=False)
    view = n.TelegramHTML(n.Tr("number", count=tc.D.count))
    for number, label in ((1, "One "), (2, "Many ")):
        result = tc.render(view, {"count": number}, target=TelegramRich, i18n=make_adapter(core))
        assert result.blocks == [InputRichBlockParagraph(text=[label, RichTextBold(text=str(number))])]
