import pytest
from aiogram.types import InputRichBlockParagraph, RichTextBold

import textcompose as tc
from textcompose import nodes as n
from textcompose import targets as t
from textcompose.targets.telegram_rich import TelegramRich


class Translator:
    def get(self, key, **params):
        return {"html": "Hello <b>{name}</b>!", "md": "Hello *{name}*!", "empty": ""}[key].format(**params)

    def get_markup_parts(self, key, locale, **params):
        if key == "empty":
            return []
        opening, closing = ("Hello <b>", "</b>!") if key == "html" else ("Hello *", "*!")
        return [opening, (params["name"], False), closing]


@pytest.mark.parametrize(
    ("parser", "key", "template"),
    [
        (n.TelegramHTML, "html", "Hello <b>{name}</b>!"),
        (n.TelegramMarkdownV2, "md", "Hello *{name}*!"),
    ],
)
@pytest.mark.parametrize("kind", ["translation", "format"])
def test_markup_sources_preserve_text_parameters(parser, key, template, kind):
    source = n.Tr(key, name=tc.D.name) if kind == "translation" else n.Format(template)
    view = parser(source)
    data = {"name": "A <b>X</b> *Z* &"}
    translator = Translator()
    rich = tc.render(view, data, target=TelegramRich, i18n=translator)
    assert rich.blocks == [InputRichBlockParagraph(text=["Hello ", RichTextBold(text=data["name"]), "!"])]
    assert tc.render(view, data, target=t.Plain, i18n=translator) == "Hello A <b>X</b> *Z* &!"
    assert (
        tc.render(view, data, target=t.TelegramHTML, i18n=translator)
        == "Hello <b>A &lt;b&gt;X&lt;/b&gt; *Z* &amp;</b>!"
    )
    assert tc.render(view, data, target=t.TelegramMarkdownV2, i18n=translator) == r"Hello *A <b\>X</b\> \*Z\* &*\!"


def test_empty_and_conditional_sources():
    assert tc.render(n.TelegramHTML(n.Tr("empty")), i18n=Translator()) == ""
    assert tc.render(n.TelegramHTML(n.Format("<b>{name}</b>", when=tc.D.show)), {"name": "x", "show": False}) == ""


def test_parts_translator_keeps_original_selector_and_insertion_contexts():
    class SelectingTranslator:
        def get_markup_parts(self, key, locale, **params):
            assert locale == "ru"
            assert params["role"] == "admin&<>*"
            assert params["count"] == 2
            if params["role"] == "admin&<>*" and params["count"] == 2:
                return [
                    "<b>",
                    (params["role"], False),
                    '</b><a href="',
                    (params["url"], False),
                    '">link</a><code>',
                    (params["code"], False),
                    "</code>",
                ]
            return ["wrong branch"]

    from aiogram.types import RichTextCode, RichTextUrl

    view = n.TelegramHTML(n.Tr("selected", locale="ru", role=tc.D.role, count=tc.D.count, url=tc.D.url, code=tc.D.code))
    data = {"role": "admin&<>*", "count": 2, "url": 'https://example.com/a?x=1&z=")*', "code": "x`<&*"}
    rich = tc.render(view, data, target=TelegramRich, translator=SelectingTranslator())
    assert rich.blocks == [
        InputRichBlockParagraph(
            text=[
                RichTextBold(text=data["role"]),
                RichTextUrl(text="link", url=data["url"]),
                RichTextCode(text=data["code"]),
            ]
        )
    ]


def test_format_dynamic_width_is_not_interpolated_as_markup():
    view = n.TelegramHTML(n.Format("<b>{number:0{width}d}</b>"))
    assert tc.render(view, {"number": 42, "width": 4}, target=t.TelegramHTML) == "<b>0042</b>"


def test_opaque_translator_returns_a_rendered_markup_string():
    translator = lambda key, **params: f"<b>{params['value']}</b>"
    assert (
        tc.render(n.TelegramHTML(n.Tr("hello", value="hello")), translator=translator, target=t.TelegramHTML)
        == "<b>hello</b>"
    )


def test_template_translator_supports_non_fluent_selectors_and_plain_tr():
    from textcompose.ext import TemplateMarkupTranslator

    def lookup(key, locale, **params):
        assert key == "status"
        return "<b>{role}</b>: <code>{message}</code>" if params["role"] == "admin&team" else "other"

    translator = TemplateMarkupTranslator(lookup)
    view = n.TelegramHTML(n.Tr("status", role=tc.D.role, message=tc.D.message))
    data = {"role": "admin&team", "message": "<b>literal</b> `*"}
    result = tc.render(view, data, target=TelegramRich, translator=translator)
    from aiogram.types import RichTextCode

    assert result.blocks == [
        InputRichBlockParagraph(text=[RichTextBold(text=data["role"]), ": ", RichTextCode(text=data["message"])])
    ]
    plain = tc.render(n.Tr("status", role=tc.D.role, message=tc.D.message), data, translator=translator)
    assert plain == "<b>admin&team</b>: <code><b>literal</b> `*</code>"


def test_non_string_translation_parameter_is_not_compared_with_empty_string():
    class Parameter:
        __hash__ = object.__hash__

        def __eq__(self, other):
            raise AssertionError("parameter must not be compared")

    value = Parameter()

    class Backend:
        def get(self, key, **params):
            return "ok"

        def get_markup_parts(self, key, locale, **params):
            assert params["value"] is value
            return ["<b>ok</b>"]

    view = n.TelegramHTML(n.Tr("key", value=tc.D.value))
    assert tc.render(view, {"value": value}, target=t.TelegramHTML, i18n=Backend()) == "<b>ok</b>"


def test_instance_markup_parts_method_is_supported_without_dynamic_attribute_lookup():
    from types import SimpleNamespace

    class Backend(SimpleNamespace):
        def __getattr__(self, name):
            raise AssertionError(f"must not probe missing dynamic attribute {name}")

    translator = Backend(
        get=lambda key, **params: "unused",
        get_markup_parts=lambda key, locale, **params: ["<b>", (params["name"], False), "</b>"],
    )
    view = n.TelegramHTML(n.Tr("hello", name=tc.D.name))
    assert tc.render(view, {"name": "<Ada>"}, target=t.TelegramHTML, i18n=translator) == "<b>&lt;Ada&gt;</b>"


def test_direct_markup_parts_iterable_works_without_translation():
    def build_parts(data):
        return ["<b>", (data["name"], False), "</b>"]

    view = n.TelegramHTML(build_parts)
    data = {"name": "</b><i>Ada</i>*"}
    assert tc.render(view, data, target=t.TelegramHTML) == "<b>&lt;/b&gt;&lt;i&gt;Ada&lt;/i&gt;*</b>"
    assert tc.render(view, data, target=t.TelegramMarkdownV2) == r"*</b\><i\>Ada</i\>\**"
    assert tc.render(view, data, target=TelegramRich).blocks == [
        InputRichBlockParagraph(text=RichTextBold(text=data["name"]))
    ]
