import inspect
import operator
from collections.abc import Callable
from copy import copy
from typing import Any

from magic_filter import MagicFilter
from magic_filter.operations import CombinationOperation

from textcompose.core.errors import ComposeError
from textcompose.core.node import Node, Or
from textcompose.core.registry import positional_names
from textcompose.core.runtime.frame import ComposeFilter, Const, Fn, Frame

_FRAME_GETTERS: dict[str, Callable[[Frame], Any]] = {
    "data": lambda f: f.data,
    "env": lambda f: f.env,
    "loop": lambda f: f.loop,
    "context": lambda f: f,
    "target": lambda f: f.target,
}


def compile_callable(fn: Callable[..., Any]) -> Fn:
    if inspect.iscoroutinefunction(fn):
        raise ComposeError(f"{fn!r}: async functions are not supported; await values before render")

    getters = []

    for name in positional_names(fn):
        getter = _FRAME_GETTERS.get(name)

        if getter is None:
            allowed = ", ".join(_FRAME_GETTERS)
            raise ComposeError(f"{fn!r}: unknown parameter {name!r}; allowed parameters are: {allowed}")

        getters.append(getter)

    match getters:
        case []:
            return lambda _: fn()
        case [g0]:
            return lambda f: fn(g0(f))
        case [g0, g1]:
            return lambda f: fn(g0(f), g1(f))
        case [g0, g1, g2]:
            return lambda f: fn(g0(f), g1(f), g2(f))
        case _:
            getters = tuple(getters)
            return lambda f: fn(*(g(f) for g in getters))


def eval_callable(fn: Callable[..., Any], frame: Frame) -> Any:
    return compile_callable(fn)(frame)


def clone_filter_prefix(flt: MagicFilter, ops: tuple[Any, ...]) -> MagicFilter:
    clone = copy(flt)
    clone._operations = ops
    return clone


def rewrite_filter_tail(flt: MagicFilter) -> Node[Any] | None:
    ops = flt._operations

    if not ops:
        return None

    last = ops[-1]

    if isinstance(last, CombinationOperation) and isinstance(last.right, Node):
        prefix = clone_filter_prefix(flt, ops[:-1])
        left = rewrite_filter_tail(prefix)

        if left is None:
            left = prefix

        if last.combinator is operator.add:
            return last.right.__radd__(left)

        if last.combinator is operator.or_ or getattr(last.combinator, "__name__", "") in ("or_op", "<lambda>"):
            return Or(left, last.right)

        raise ComposeError(f"Unsupported operator with Node: {last.combinator!r}")

    for op in ops:
        for attr in ("right", "comparator", "function"):
            value = getattr(op, attr, None)

            if isinstance(value, Node):
                raise ComposeError(f"{type(value).__name__} cannot be used inside a MagicFilter comparison or function")

    return None


def compile_magic_filter(flt: MagicFilter, resolve_operand: Callable[[MagicFilter], Fn] | None = None) -> Fn:
    """Resolve `MagicFilter` against `Frame`, compiling custom `MagicFilter` operands via `resolve_operand`."""
    if resolve_operand is not None and flt._operations:
        new_ops = None
        for idx, op in enumerate(flt._operations):
            right = getattr(op, "right", None)
            if isinstance(right, MagicFilter) and type(right) not in (MagicFilter, ComposeFilter):
                if new_ops is None:
                    new_ops = list(flt._operations)
                op_copy: Any = copy(op)
                resolved = resolve_operand(right)
                if isinstance(resolved, Const):
                    op_copy.right = resolved.value
                    if hasattr(op_copy, "_resolve_right"):
                        op_copy._resolve_right = None
                else:
                    op_copy.right = resolved
                    if hasattr(op_copy, "_resolve_right"):
                        op_copy._resolve_right = resolved
                new_ops[idx] = op_copy
        if new_ops is not None:
            flt = clone_filter_prefix(flt, tuple(new_ops))
    return flt.resolve
