import os
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

pytest.importorskip("jinja2")
from jinja2 import DictLoader, Environment, FileSystemBytecodeCache, FileSystemLoader

import textcompose as tc
from textcompose import nodes as n
from textcompose import targets as t
from textcompose.ext import ComposeError, renders
from textcompose.integrations.jinja import Jinja, JinjaTemplate
from textcompose.targets.telegram_rich import TelegramRich


def test_jinja_plain_and_markup_source_modes():
    env = Environment()
    env.filters["shout"] = str.upper
    view = Jinja("{{ name | shout }} {{ env.suffix }}")
    assert tc.render(view, {"name": "<Ada>"}, target=t.TelegramHTML, suffix="&", jinja_env=env) == "&lt;ADA&gt; &amp;"
    assert env.autoescape is False

    # Wrapping Jinja in n.TelegramHTML / n.Md parses template markup while keeping substitutions literal across ALL targets!
    html_view = n.TelegramHTML(Jinja("<b>{{ name }}</b>"))
    assert tc.render(html_view, {"name": "<Ada>"}, target=t.TelegramHTML, jinja_env=env) == "<b>&lt;Ada&gt;</b>"
    assert tc.render(html_view, {"name": "<Ada>"}, target=t.TelegramEntities, jinja_env=env) == {
        "text": "<Ada>",
        "entities": [{"type": "bold", "offset": 0, "length": 5}],
    }
    assert tc.render(html_view, {"name": "<Ada>"}, target=t.Plain, jinja_env=env) == "<Ada>"
    assert tc.render(html_view, {"name": "<Ada>"}, target=TelegramRich, jinja_env=env)["blocks"] == [
        {"type": "paragraph", "text": {"type": "bold", "text": "<Ada>"}}
    ]

    md_view = n.Md(Jinja("**{{ name }}**"))
    assert tc.render(md_view, {"name": "*Ada*"}, target=t.TelegramHTML, jinja_env=env) == "<b>*Ada*</b>"


def test_jinja_applies_context_dependent_formatters_concurrently():
    class Item:
        pass

    class Custom(t.TelegramHTML):
        @renders(Item)
        def item(self, value: Item, env):
            return f"<{env.label}>"

    renderer = tc.compile(n.TelegramHTML(Jinja("<b>{{ item }}</b>")), target=Custom)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda label: renderer({"item": Item()}, label=label), ["A", "B"]))
    assert results == ["<b>&lt;A&gt;</b>", "<b>&lt;B&gt;</b>"]


def test_jinja_loop_and_services():
    view = Jinja("{% for x in xs %}{{ x }}{% endfor %} {{ env.service.value }}")
    assert tc.render(view, {"xs": [1, 2]}, service=SimpleNamespace(value="ok")) == "12 ok"


def test_jinja_template_from_file(tmp_path):
    (tmp_path / "greeting.j2").write_text("Hello {{ name }}", encoding="utf-8")
    env = Environment(loader=FileSystemLoader(tmp_path))
    assert tc.render(JinjaTemplate("greeting.j2"), {"name": "Ada"}, jinja_env=env) == "Hello Ada"


def test_environment_is_selected_per_render_and_cached():
    first = Environment()
    second = Environment()
    first.filters["label"] = lambda value: f"first:{value}"
    second.filters["label"] = lambda value: f"second:{value}"
    renderer = tc.compile(Jinja("{{ value | label }}"))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda env: renderer({"value": "x"}, jinja_env=env), [first, second] * 4))
    assert results == ["first:x", "second:x"] * 4


def test_environment_errors_and_named_template_reload(tmp_path):
    renderer = tc.compile(JinjaTemplate("greeting.j2"))
    with pytest.raises(ComposeError, match="requires a Jinja environment with a loader"):
        renderer()
    with pytest.raises(ComposeError, match="jinja_env must be"):
        renderer(jinja_env=object())
    with pytest.raises(ComposeError, match="Async Jinja"):
        renderer(jinja_env=Environment(enable_async=True))
    path = tmp_path / "greeting.j2"
    path.write_text("Hello", encoding="utf-8")
    env = Environment(loader=FileSystemLoader(tmp_path), auto_reload=True)
    assert renderer(jinja_env=env) == "Hello"
    old_mtime = path.stat().st_mtime_ns
    path.write_text("Goodbye!", encoding="utf-8")
    os.utime(path, ns=(old_mtime + 2_000_000_000, old_mtime + 2_000_000_000))
    assert renderer(jinja_env=env) == "Goodbye!"


def test_bytecode_cache_does_not_bypass_html_escaping(tmp_path):
    env = Environment(loader=DictLoader({"main": "{{ value }}"}), bytecode_cache=FileSystemBytecodeCache(tmp_path))
    data = {"value": "<b>unsafe</b>"}
    assert tc.render(JinjaTemplate("main"), data, jinja_env=env) == "<b>unsafe</b>"
    assert tc.render(n.TelegramHTML(JinjaTemplate("main")), data, target=t.TelegramHTML, jinja_env=env) == (
        "&lt;b&gt;unsafe&lt;/b&gt;"
    )
    assert env.get_template("main").render(data) == "<b>unsafe</b>"


def test_nested_templates_keep_render_frame_concurrently():
    class Item:
        pass

    class Custom(t.TelegramHTML):
        @renders(Item)
        def item(self, value: Item, env):
            return env.label

    env = Environment(
        loader=DictLoader(
            {
                "main": '{% include "part" %} {% import "macro" as m %}<b>{{ m.show(item) }}</b>',
                "part": "<b>{{ item }}</b>",
                "macro": "{% macro show(value) %}{{ value }}{% endmacro %}",
            }
        )
    )
    renderer = tc.compile(n.TelegramHTML(JinjaTemplate("main")), target=Custom)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda label: renderer({"item": Item()}, jinja_env=env, label=label), ["A", "B"]))
    assert results == ["<b>A</b> <b>A</b>", "<b>B</b> <b>B</b>"]


def test_jinja_markup_source_rejects_node_values():
    view = n.TelegramHTML(Jinja("<b>{{ badge }}</b>"))
    with pytest.raises(ComposeError, match="does not support Node values"):
        tc.render(view, {"badge": n.Bold("Ada")}, target=t.TelegramHTML)
