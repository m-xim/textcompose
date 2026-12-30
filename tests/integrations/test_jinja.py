from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

pytest.importorskip("jinja2")
from jinja2 import Environment, FileSystemLoader

import textcompose as tc
from textcompose import nodes as n
from textcompose import targets as t
from textcompose.ext import ComposeError, renders
from textcompose.integrations.jinja import Jinja, JinjaTemplate


def test_jinja_modes_and_custom_environment():
    env = Environment()
    env.filters["shout"] = str.upper
    view = Jinja("{{ name | shout }} {{ env.suffix }}", environment=env)
    assert tc.render(view, {"name": "<Ada>"}, target=t.TelegramHTML, suffix="&") == "&lt;ADA&gt; &amp;"
    assert env.autoescape is False
    view = Jinja("<b>{{ name }}</b>", markup="html", environment=env)
    assert tc.render(view, {"name": "<Ada>"}, target=t.TelegramHTML) == "<b>&lt;Ada&gt;</b>"
    with pytest.raises(ComposeError):
        tc.compile(view, target=t.Plain)


def test_jinja_applies_context_dependent_formatters_concurrently():
    class Item:
        pass

    class Custom(t.TelegramHTML):
        @renders(Item)
        def item(self, value: Item, env):
            return n.Bold(env.label)

    renderer = tc.compile(Jinja("{{ item }}", markup="html"), target=Custom)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda label: renderer({"item": Item()}, label=label), ["A", "B"]))
    assert results == ["<b>A</b>", "<b>B</b>"]


def test_jinja_loop_and_services():
    view = Jinja("{% for x in xs %}{{ x }}{% endfor %} {{ env.service.value }}")
    assert tc.render(view, {"xs": [1, 2]}, service=SimpleNamespace(value="ok")) == "12 ok"


def test_jinja_template_from_file(tmp_path):
    (tmp_path / "greeting.j2").write_text("Hello {{ name }}", encoding="utf-8")
    env = Environment(loader=FileSystemLoader(tmp_path))
    assert tc.render(JinjaTemplate("greeting.j2", environment=env), {"name": "Ada"}) == "Hello Ada"
