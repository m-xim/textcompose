from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Barrier, Event, Thread

import pytest

import textcompose as tc
from textcompose.core.runtime.frame import Const
from textcompose.nodes.blocks import Doc, Paragraph
from textcompose.targets import Plain, TelegramHTML


def test_mutation_is_visible_by_default_and_bypassing_cache():
    view = Paragraph("old")
    snapshot = tc.compile(view, cache=True)
    view.__dict__["content"] = ("new",)
    assert snapshot() == "old"
    assert tc.render(view) == "new"
    assert tc.compile(view, cache=False)() == "new"
    assert view.render(cache=False) == "new"
    tc.clear_cache(view)
    assert tc.render(view, cache=True) == "new"

    target = TelegramHTML()
    doc = Doc(Paragraph("a"), Paragraph("b"))
    assert tc.render(doc, target=target) == "a\n\nb"
    target.block_sep = "\n"
    assert tc.render(doc, target=target) == "a\nb"


def test_cache_is_bounded_fifo_and_accepts_unhashable_targets():
    @dataclass(eq=True)
    class UnhashablePlain(Plain):
        label: int = 0

    view = Paragraph("hello")
    targets = [UnhashablePlain(i) for i in range(9)]
    first = tc.compile(view, targets[0], cache=True)
    equal_target = UnhashablePlain(0)
    assert targets[0] == equal_target
    assert tc.compile(view, equal_target, cache=True) is not first
    for target in targets[1:]:
        assert tc.compile(view, target, cache=True)() == "hello"
    assert len(vars(view)["_renderer_cache"]) == 8
    assert tc.compile(view, targets[0], cache=True) is not first


def test_cache_concurrent_misses_publish_one_renderer_without_locking_user_code():
    barrier = Barrier(2)

    class View(Paragraph):
        def compile(self, compiler, required_slots):  # ty: ignore[incompatible-method-override]
            barrier.wait(timeout=5)
            return Const("ok")

    view = View("hello")
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(tc.compile, view, TelegramHTML, cache=True) for _ in range(2)]
        first, second = [future.result(timeout=10) for future in futures]
    assert first is second
    assert first() == "ok"
    assert len(vars(view)["_renderer_cache"]) == 1


def test_clearing_cache_prevents_in_flight_compile_from_repopulating_it():
    started = Event()
    proceed = Event()

    class View(Paragraph):
        def compile(self, compiler, required_slots):  # ty: ignore[incompatible-method-override]
            started.set()
            assert proceed.wait(timeout=5)
            return Const("ok")

    view = View("hello")
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(tc.compile, view, TelegramHTML, cache=True)
        assert started.wait(timeout=5)
        tc.clear_cache(view)
        proceed.set()
        assert future.result(timeout=5)() == "ok"
    assert "_renderer_cache" not in vars(view)


@pytest.mark.parametrize("operation", ["clear", "evict"])
def test_cache_releases_objects_after_unlocking(operation):
    other = Paragraph("other")
    completed = []

    class WatchedTarget(Plain):
        def __del__(self):
            done = Event()

            def clear_other():
                tc.clear_cache(other)
                done.set()

            Thread(target=clear_other, daemon=True).start()
            completed.append(done.wait(timeout=1))

    view = Paragraph("test")
    tc.compile(view, WatchedTarget(), cache=True)
    if operation == "clear":
        tc.clear_cache(view)
    else:
        for _ in range(8):
            tc.compile(view, Plain(), cache=True)
    assert completed == [True]


def test_nested_nodes_are_compiled_for_each_occurrence_and_root():
    from textcompose.nodes.blocks import Doc, Quote

    calls = []

    class Counted(Paragraph):
        def compile(self, compiler, required_slots):  # ty: ignore[incompatible-method-override]
            calls.append(compiler.ancestors)
            return Const("hello")

    shared = Counted("hello")
    assert tc.compile(Doc(shared, shared), cache=True)() == "hello\n\nhello"
    assert tc.compile(Doc(shared), cache=True)() == "hello"
    assert len(calls) == 3

    assert tc.compile(Doc(Counted("hello")), cache=True)() == "hello"
    assert tc.compile(Doc(Quote(shared)), cache=True)() != ""
    assert tc.compile(Doc(shared), TelegramHTML, cache=True)() == "hello"
    assert len(calls) == 6


def test_clear_parent_cache_recompiles_child_and_preserves_old_snapshot():
    from textcompose.nodes.blocks import Doc

    child = Paragraph("old")
    parent = Doc(child)
    snapshot = tc.compile(parent, cache=True)
    child.__dict__["content"] = ("new",)
    assert tc.compile(Doc(child), cache=True)() == "new"
    assert tc.compile(Doc(child), cache=False)() == "new"
    tc.clear_cache(parent)
    assert tc.compile(parent, cache=True)() == "new"
    assert snapshot() == "old"


def test_nodes_from_render_data_are_evaluated_live():
    from textcompose.nodes.blocks import Doc

    renderer = tc.compile(Doc(tc.D.item), cache=True)
    live = Paragraph("old")
    assert renderer({"item": live}) == "old"
    live.__dict__["content"] = ("new",)
    assert renderer({"item": live}) == "new"


def test_clearing_parent_during_compile_prevents_publishing_renderer():
    from textcompose.nodes.blocks import Doc

    started = Event()
    proceed = Event()

    class Child(Paragraph):
        def compile(self, compiler, required_slots):  # ty: ignore[incompatible-method-override]
            started.set()
            assert proceed.wait(timeout=5)
            return Const("ok")

    child = Child("ok")
    parent = Doc(child)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(tc.compile, parent, cache=True)
        assert started.wait(timeout=5)
        tc.clear_cache(parent)
        proceed.set()
        assert future.result(timeout=5)() == "ok"
    assert "_renderer_cache" not in vars(parent)
