from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import textcompose as tc
from textcompose.nodes.inline import Text


def test_empty_render_environment_is_not_shared_between_calls():
    def mutate_environment(env):
        previous = getattr(env, "seen", False)
        env.seen = True
        return previous

    renderer = tc.compile(Text(mutate_environment))
    assert renderer() == "False"
    assert renderer() == "False"
    assert tc.compile(Text(mutate_environment))() == "False"


def test_concurrent_renders_have_independent_empty_environments():
    barrier = Barrier(2)

    def value(data, env):
        env.name = data["name"]
        barrier.wait(timeout=5)
        return env.name

    renderer = tc.compile(Text(value))
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(renderer, {"name": "first"})
        second = pool.submit(renderer, {"name": "second"})
        assert first.result(timeout=10) == "first"
        assert second.result(timeout=10) == "second"
