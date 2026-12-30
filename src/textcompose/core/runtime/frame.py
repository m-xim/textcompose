from __future__ import annotations

import operator
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from magic_filter import MagicFilter
from magic_filter.exceptions import RejectOperations
from magic_filter.operations import BaseOperation, ImportantCombinationOperation

Env = SimpleNamespace


@dataclass(frozen=True, slots=True)
class Loop:
    item: Any
    index: int
    parent: Loop | None = None


class _MappingAttribute(BaseOperation):
    __slots__ = ("name",)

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


class ComposeFilter(MagicFilter):
    __slots__ = ("__weakref__",)

    __hash__ = object.__hash__

    def __getattr__(self, item: str) -> ComposeFilter:
        if item.startswith("_"):
            raise AttributeError(f"{type(self).__name__!r} object has no attribute {item!r}")
        return self._extend(_MappingAttribute(item))  # type: ignore[return-value]

    def __or__(self, other: Any) -> ComposeFilter:
        return self._extend(
            ImportantCombinationOperation(
                right=other,
                combinator=lambda left, right: (
                    operator.or_(left, right)
                    if isinstance(left, (int, set, frozenset, dict)) and isinstance(right, (int, set, frozenset, dict))
                    else (left or right)
                ),
            )
        )  # type: ignore[return-value]

    def __rand__(self, other: Any) -> Any:
        if type(other) in (tuple, list, dict):
            from textcompose.core.structure import structural_node
            from textcompose.nodes.control import If

            return If(self, structural_node(other))
        return super().__rand__(other)


C = ComposeFilter()
D = C.data
L = C.loop


@dataclass(frozen=True, slots=True)
class Frame:
    data: Any = None
    env: Env = field(default_factory=Env)
    loop: Loop | None = None
    draft: bool = False
    target: type | None = None
    format: Any = None
    _slots: tuple[Any, ...] = ()

    def with_loop(self, item: Any, index: int) -> Frame:
        return Frame(
            data=self.data,
            env=self.env,
            loop=Loop(item=item, index=index, parent=self.loop),
            draft=self.draft,
            target=self.target,
            format=self.format,
            _slots=self._slots,
        )

    def with_slots(self, slots: tuple[Any, ...]) -> Frame:
        return Frame(
            data=self.data,
            env=self.env,
            loop=self.loop,
            draft=self.draft,
            target=self.target,
            format=self.format,
            _slots=slots,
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
