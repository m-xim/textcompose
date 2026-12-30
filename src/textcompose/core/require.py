from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from magic_filter import MagicFilter


def _not_none(value: Any) -> bool:
    return value is not None


@dataclass(frozen=True, slots=True)
class Require:
    predicate: Callable[[Any], object] | MagicFilter | None = None
    raw: bool = False
    _check: Callable[[Any], bool] = field(init=False, repr=False, compare=False, hash=False)

    def __post_init__(self) -> None:
        pred = self.predicate
        if pred is None:
            check: Callable[[Any], bool] = _not_none
        elif isinstance(pred, MagicFilter):
            from textcompose.core.runtime.frame import ComposeFilter, Frame

            resolve = pred.resolve
            if isinstance(pred, ComposeFilter):
                check = lambda value, _r=resolve, _f=Frame: bool(_r(_f(data=value)))
            else:
                check = lambda value, _r=resolve: bool(_r(value))
        else:
            check = lambda value, _p=pred: bool(_p(value))
        object.__setattr__(self, "_check", check)

    def accepts(self, value: Any) -> bool:
        return self._check(value)
