import gc
import linecache

import textcompose as tc
from textcompose.core.code_tools import (
    CodeScope,
    ConstRef,
    FunctionBuilder,
    If,
    Lit,
    Var,
    assign,
    ret,
)
from textcompose.nodes import Bold, Code, Doc, For, Heading, Paragraph
from textcompose.targets import TelegramHTML


def test_code_scope_deduplicates_and_avoids_collisions() -> None:
    scope = CodeScope()
    scope.reserve("frame")
    obj = object()
    name1 = scope.ref(obj, hint="obj")
    name2 = scope.ref(obj, hint="obj")
    assert name1 == name2
    assert name1 != "frame"
    assert scope.namespace[name1] is obj


def test_function_builder_generates_and_cleans_linecache() -> None:
    fb = FunctionBuilder(name="add_one", params=("x",))
    fb.add(If(Var("x") < Lit(0), (ret(Lit(0)),)))
    fb.add(assign("res", ConstRef(lambda v: v + 1, hint="inc").call(Var("x"))))
    fb.add(ret(Var("res")))

    fn, source = fb.build(filename_prefix="<test_tc>")
    assert "def add_one(x):" in source
    assert fn(5) == 6
    assert fn(-1) == 0

    matching = [k for k in linecache.cache if k.startswith("<test_tc>_")]
    assert matching

    del fn
    gc.collect()
    remaining = [k for k in matching if k in linecache.cache]
    assert not remaining


def test_renderer_exposes_generated_source_and_matches_render() -> None:
    doc = Doc(
        Heading("Report: ", tc.D.title),
        Paragraph("Hello, ", Bold(tc.D.user.name), "!"),
        Paragraph("Count: ", Code(tc.D.count), " items."),
        For(tc.D.items, tc.L.item, sep=", "),
    )
    data = {"title": "Q4", "user": {"name": "Ada"}, "count": 3, "items": ["alpha", "beta", "gamma"]}

    renderer = tc.compile(doc, target=TelegramHTML)
    assert renderer.source is not None
    assert "def _tc_render_root(frame):" in renderer.source
    assert renderer(data) == tc.render(doc, data, target=TelegramHTML)
