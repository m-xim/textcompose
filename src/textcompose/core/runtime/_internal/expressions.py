import inspect
import operator
from collections.abc import Callable, Mapping
from contextvars import ContextVar
from copy import copy
from dataclasses import replace
from typing import Any

from magic_filter import MagicFilter
from magic_filter.exceptions import RejectOperations
from magic_filter.operations import (
    BaseOperation,
    CombinationOperation,
    ComparatorOperation,
    ExtractOperation,
    FunctionOperation,
    GetAttributeOperation,
    RCombinationOperation,
    SelectorOperation,
)

from textcompose.core.errors import ComposeError
from textcompose.core.node import Node, Or
from textcompose.core.registry import positional_names
from textcompose.core.runtime.frame import ComposeFilter, Fn, Frame

_FRAME_GETTERS: dict[str, Callable[[Frame], Any]] = {
    "data": lambda f: f.data,
    "env": lambda f: f.env,
    "loop": lambda f: f.loop,
    "context": lambda f: f,
    "target": lambda f: f.target,
}


def compile_callable(fn: Callable[..., Any]) -> Fn:
    """Validate callable signature once at compile time and bind a specialized fast closure."""
    if inspect.iscoroutinefunction(fn):
        raise ComposeError(f"{fn!r}: async functions are not supported; await values before render")
    names = positional_names(fn)
    getters: list[Callable[[Frame], Any]] = []
    for name in names:
        getter = _FRAME_GETTERS.get(name)
        if getter is None:
            allowed = ", ".join(_FRAME_GETTERS)
            raise ComposeError(f"{fn!r}: unknown parameter {name!r}; allowed parameters are: {allowed}")
        getters.append(getter)

    match getters:
        case []:
            return lambda _f: fn()
        case [g0]:
            return lambda f: fn(g0(f))
        case [g0, g1]:
            return lambda f: fn(g0(f), g1(f))
        case [g0, g1, g2]:
            return lambda f: fn(g0(f), g1(f), g2(f))
        case _:
            g_tuple = tuple(getters)
            return lambda f: fn(*(g(f) for g in g_tuple))


def clone_filter_prefix(flt: MagicFilter, ops: tuple[Any, ...]) -> MagicFilter:
    # Copying preserves subclass state and lets MagicFilter initialize or reset
    # any cached resolver it owns.  Do not construct an uninitialized instance.
    clone = copy(flt)
    clone._operations = ops
    return clone


class MappingAttribute(BaseOperation):
    """An attribute lookup which treats mappings as data, not as objects."""

    def __init__(self, name: str) -> None:
        self.name = name

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if isinstance(value, Mapping):
            try:
                return value[self.name]
            except KeyError as exc:
                raise RejectOperations from exc
        try:
            return getattr(value, self.name)
        except AttributeError as exc:
            raise RejectOperations from exc


def rewrite_filter_tail(flt: MagicFilter) -> Node[Any] | None:
    """If `flt` ends with `+ Node` or `| Node`, rewrite into `Group` or `Or`.

    Raises `ComposeError` if a `Node` is buried inside a non-tail comparison or call operation.
    """
    ops = flt._operations
    if not ops:
        return None

    last = ops[-1]
    if isinstance(last, CombinationOperation) and isinstance(last.right, Node):
        prefix = clone_filter_prefix(flt, ops[:-1])
        rewritten_left: Any = rewrite_filter_tail(prefix) or prefix
        if last.combinator is operator.add:
            return last.right.__radd__(rewritten_left)
        if last.combinator is operator.or_ or getattr(last.combinator, "__name__", "") == "or_op":
            return Or(rewritten_left, last.right)
        raise ComposeError(f"Unsupported operator with Node inside MagicFilter: {last.combinator!r}")

    for op in ops:
        for attr in ("right", "comparator", "function"):
            val = getattr(op, attr, None)
            if isinstance(val, Node):
                raise ComposeError(
                    f"{type(val).__name__} cannot be used inside a MagicFilter comparison or function; "
                    "only tail `+` and `|` with nodes are supported"
                )
    return None


# Bound operands can use a different frame root or a target-specific resolver.
# ContextVar keeps nested and concurrent renders independent without changing
# MagicFilter's input value or its collection-mode execution.
_active_filter_frame: ContextVar[tuple[Frame, Any]] = ContextVar("textcompose_filter_frame")


class FrameOperand(MagicFilter):
    __slots__ = ("check_node", "fn", "relative")

    def __init__(self, fn: Fn, *, check_node: bool = False, relative: bool = True) -> None:
        super().__init__()
        self.fn = fn
        self.check_node = check_node
        self.relative = relative

    def resolve(self, value: Any) -> Any:
        frame, root = _active_filter_frame.get()
        # MagicFilter collection modes evaluate operands against each item.
        if self.relative and value is not root:
            frame = replace(frame, data=value)
        result = self.fn(frame)
        if self.check_node and isinstance(result, Node):
            raise ComposeError(f"{type(result).__name__} cannot be used in a MagicFilter comparison")
        return result


def combine_compatible(combinator: Callable[[Any, Any], Any]) -> Callable[[Any, Any], Any]:
    if combinator is operator.or_:

        def fallback(left: Any, right: Any) -> Any:
            if isinstance(left, (int, set, frozenset, dict)) and isinstance(right, (int, set, frozenset, dict)):
                return operator.or_(left, right)
            return left or right

        return fallback
    if getattr(combinator, "__name__", "") in ("or_op", "and_op"):
        return combinator

    def combine(left: Any, right: Any) -> Any:
        return None if left is None else combinator(left, right)

    return combine


def adapt_filter(flt: MagicFilter, bind_operand: Callable[[MagicFilter], Fn]) -> tuple[MagicFilter, bool]:
    adapted: list[BaseOperation] = []
    needs_frame = False

    def operand(value: Any, *, check_node: bool = False) -> Any:
        nonlocal needs_frame
        if not isinstance(value, MagicFilter):
            if check_node and isinstance(value, Node):
                raise ComposeError(f"{type(value).__name__} cannot be used in a MagicFilter comparison")
            return value
        needs_frame = True
        return FrameOperand(
            bind_operand(value),
            check_node=check_node,
            relative=not (isinstance(value, ComposeFilter) and value.is_context),
        )

    for original in flt._operations:
        if type(original) is GetAttributeOperation:
            adapted.append(MappingAttribute(original.name))
        elif isinstance(original, (ComparatorOperation, CombinationOperation, RCombinationOperation)):
            op = copy(original)
            cached_op: Any = op
            if isinstance(op, RCombinationOperation):
                op.left = operand(op.left)
                if hasattr(op, "_resolve_left"):
                    cached_op._resolve_left = op.left.resolve if isinstance(op.left, MagicFilter) else None
            else:
                op.right = operand(op.right, check_node=isinstance(op, ComparatorOperation))
                if hasattr(op, "_resolve_right"):
                    cached_op._resolve_right = op.right.resolve if isinstance(op.right, MagicFilter) else None
            if isinstance(op, CombinationOperation):
                op.combinator = combine_compatible(op.combinator)
            adapted.append(op)
        elif isinstance(original, FunctionOperation):
            op = copy(original)
            op.args = tuple(operand(arg) for arg in op.args)
            op.kwargs = {key: operand(value) for key, value in op.kwargs.items()}
            adapted.append(op)
        elif type(original) in (SelectorOperation, ExtractOperation):
            op = copy(original)
            name = "inner" if type(original) is SelectorOperation else "extractor"
            nested, nested_needs_frame = adapt_filter(getattr(op, name), bind_operand)
            setattr(op, name, nested)
            needs_frame = needs_frame or nested_needs_frame
            adapted.append(op)
        else:
            adapted.append(original)
    return clone_filter_prefix(flt, tuple(adapted)), needs_frame


def compile_magic_filter(flt: MagicFilter, resolve_operand: Callable[[MagicFilter], Fn] | None = None) -> Fn:
    """Bind a mapping-aware MagicFilter to its render frame."""
    if isinstance(flt, ComposeFilter) and flt.is_context:
        get_root: Fn = lambda f: f
    else:
        get_root = lambda f: f.data

    if not flt._operations:
        return get_root

    adapted, needs_frame = adapt_filter(flt, resolve_operand or compile_magic_filter)
    if not needs_frame:
        return lambda frame: adapted.resolve(get_root(frame))

    def evaluate(frame: Frame) -> Any:
        root = get_root(frame)
        token = _active_filter_frame.set((frame, root))
        try:
            return adapted.resolve(root)
        finally:
            _active_filter_frame.reset(token)

    return evaluate
