from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from textcompose.core.runtime.frame import NONE_CONST, Const, Fn, Frame
from textcompose.core.schema import SlotSpec


@dataclass(frozen=True, slots=True)
class RequiredValue:
    index: int

    def __call__(self, frame: Frame) -> Any:
        return frame._slots[self.index]


def prepare(specs: list[tuple[SlotSpec, Fn]]) -> tuple[dict[str, Fn], Callable[[Fn], Fn], bool]:
    failed = any(isinstance(fn, Const) and not spec.require.accepts(fn.value) for spec, fn in specs if spec.require)
    slots: dict[str, Fn] = {}
    dynamic_list: list[tuple[Any, Fn]] = []

    for spec, fn in specs:
        if isinstance(fn, Const) and not failed:
            slots[spec.name] = fn
        else:
            idx = len(dynamic_list)
            slots[spec.name] = RequiredValue(idx)
            if spec.require is not None:
                dynamic_list.append((spec.require, fn))

    dynamic = tuple(dynamic_list)

    def wrap(body: Fn) -> Fn:
        if failed:
            return NONE_CONST
        if not dynamic:
            return body
        if len(dynamic) == 1:
            req0, fn0 = dynamic[0]
            check0 = req0.accepts

            def render_one(frame: Frame) -> Any:
                v0 = fn0(frame)
                if not check0(v0):
                    return None
                return body(frame.with_slots((v0,)))

            return render_one

        def render_many(frame: Frame) -> Any:
            evaluated: list[Any] = []
            for req, fn in dynamic:
                value = fn(frame)
                if not req.accepts(value):
                    return None
                evaluated.append(value)
            return body(frame.with_slots(tuple(evaluated)))

        return render_many

    return slots, wrap, failed
