from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from magic_filter import MagicFilter

Env = SimpleNamespace


@dataclass(frozen=True, slots=True)
class Loop:
    item: Any
    index: int
    parent: Loop | None = None


class ComposeFilter(MagicFilter):
    __slots__ = ("__weakref__", "is_context")

    __hash__ = object.__hash__

    def __init__(self, *, operations: tuple[Any, ...] = (), is_context: bool = False) -> None:
        super().__init__(operations=operations)
        self.is_context = is_context

    def _extend(self, operation: Any) -> ComposeFilter:
        return type(self)(operations=(*self._operations, operation), is_context=self.is_context)

    def _replace_last(self, operation: Any) -> ComposeFilter:
        return type(self)(operations=(*self._operations[:-1], operation), is_context=self.is_context)

    def _exclude_last(self) -> ComposeFilter:
        return type(self)(operations=self._operations[:-1], is_context=self.is_context)

    def __rand__(self, other: Any) -> Any:
        if type(other) in (tuple, list, dict):
            from textcompose.core.structure import structural_node
            from textcompose.nodes.control import If

            return If(self, structural_node(other))
        return super().__rand__(other)


C = ComposeFilter(is_context=True)
D = ComposeFilter()
L = C.attr_("loop")


@dataclass(frozen=True, slots=True)
class Frame:
    data: Any = None
    env: Env = field(default_factory=Env)
    loop: Loop | None = None
    draft: bool = False
    target: type | None = None
    format: Any = None

    def with_loop(self, item: Any, index: int) -> Frame:
        return Frame(
            data=self.data,
            env=self.env,
            loop=Loop(item=item, index=index, parent=self.loop),
            draft=self.draft,
            target=self.target,
            format=self.format,
        )


type Fn = Callable[[Frame], Any]


class Const[T]:
    __slots__ = ("value",)

    def __init__(self, value: T) -> None:
        self.value = value

    def __call__(self, frame: Frame) -> T:
        return self.value

    def __repr__(self) -> str:
        return f"Const({self.value!r})"


NONE_CONST = Const(None)
EMPTY_FRAME = Frame(data={}, env=Env())


def normalize_empty(value: Any) -> Any:
    """Normalize `None`, `""`, `[]`, and `()` to `None`; keep `0`, `0.0`, `Decimal(0)`, and `False`."""
    if value is None:
        return None
    if isinstance(value, (str, list, tuple)) and len(value) == 0:
        return None
    return value
