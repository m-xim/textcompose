from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from magic_filter import MagicFilter


@dataclass(frozen=True, slots=True)
class Require:
    predicate: Callable[[Any], object] | MagicFilter | None = None
    raw: bool = False

    def accepts(self, value: Any) -> bool:
        if self.predicate is None:
            return value is not None
        if isinstance(self.predicate, MagicFilter):
            return bool(self.predicate.resolve(value))
        return bool(self.predicate(value))
