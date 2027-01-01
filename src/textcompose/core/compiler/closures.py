from collections.abc import Callable
from typing import Any

from textcompose.core.runtime.frame import EMPTY_FRAME, NONE_CONST, Const, Fn, Frame, normalize_empty


def fold(out: Fn, *inputs: Fn) -> Fn:
    if all(isinstance(fn, Const) for fn in inputs):
        value = out(EMPTY_FRAME)
        return NONE_CONST if value is None else Const(value)
    return out


def transform[T, U](fn: Callable[[Frame], T], operation: Callable[[T], U]) -> Callable[[Frame], U]:
    """Apply `operation` while folding constants without `normalize_empty`."""
    if isinstance(fn, Const):
        return Const(operation(fn.value))

    def transformed(frame: Frame) -> Any:
        return operation(fn(frame))

    return transformed


def wrap_non_none(fn: Fn, wrapper: Callable[[Any], Any]) -> Fn:
    if isinstance(fn, Const):
        return NONE_CONST if fn.value is None else Const(wrapper(fn.value))

    def wrapped(frame: Frame) -> Any:
        value = fn(frame)
        return None if value is None else wrapper(value)

    return wrapped


def join_inline(
    fns: list[Fn],
    join: Callable[[list[Any], str], Any],
    *,
    sep: str = "",
    force_join: bool = False,
) -> Fn:
    if not fns:
        return NONE_CONST

    # Merge adjacent non-None constant fragments once at compile time.
    merged: list[Fn] = []
    const_run: list[Any] = []

    def flush_consts() -> None:
        if not const_run:
            return
        if len(const_run) == 1:
            merged.append(Const(const_run[0]))
        else:
            val = normalize_empty(join(list(const_run), sep))
            if val is not None:
                merged.append(Const(val))
        const_run.clear()

    for fn in fns:
        if isinstance(fn, Const):
            if fn.value is not None:
                const_run.append(fn.value)
        else:
            flush_consts()
            merged.append(fn)
    flush_consts()

    if not merged:
        return NONE_CONST
    if len(merged) == 1:
        if isinstance(merged[0], Const):
            if not force_join:
                return merged[0]
            val = normalize_empty(join([merged[0].value], sep))
            return NONE_CONST if val is None else Const(val)
        if not force_join:
            return merged[0]

    parts_fns = tuple(merged)

    def join_many(frame: Frame) -> Any:
        parts = [value for fn in parts_fns if (value := fn(frame)) is not None]
        if not parts:
            return None
        if len(parts) == 1 and not force_join:
            return parts[0]
        return normalize_empty(join(parts, sep))

    return fold(join_many, *parts_fns)


def join_blocks(
    fns: list[Fn],
    join: Callable[[list[Any]], Any],
    normalize_stream: Callable[[list[Any]], list[Any]],
    *,
    has_native: bool,
) -> Fn:
    block_fns = tuple(fns)

    def render_blocks(frame: Frame) -> Any:
        raw_blocks: list[Any] = []
        for fn in block_fns:
            evaluated = fn(frame)
            if evaluated is None:
                continue
            if not has_native and isinstance(evaluated, list):
                raw_blocks.extend(evaluated)
            else:
                raw_blocks.append(evaluated)
        normalized = normalize_stream(raw_blocks)
        if not normalized:
            return None
        return normalize_empty(join(normalized))

    return render_blocks
