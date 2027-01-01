from __future__ import annotations

from typing import Any


class CodeScope:
    """Manages a collision-free namespace for generated Python code.

    External Python objects are registered with ``ref(value)`` and returned as
    stable identifier names (deduplicated by object identity).
    """

    __slots__ = ("_by_id", "_names", "_namespace", "_prefix")

    def __init__(self, prefix: str = "_c") -> None:
        self._prefix = prefix
        self._namespace: dict[str, Any] = {}
        self._by_id: dict[int, str] = {}
        self._names: set[str] = set()

    @property
    def namespace(self) -> dict[str, Any]:
        return self._namespace

    def reserve(self, name: str) -> str:
        """Reserve a local/parameter name so generated globals never collide with it."""
        self._names.add(name)
        return name

    def fresh(self, hint: str = "v") -> str:
        """Allocate a unique variable name within this scope."""
        idx = 0
        while True:
            candidate = f"_{hint}_{idx}"
            if candidate not in self._names and candidate not in self._namespace:
                self._names.add(candidate)
                return candidate
            idx += 1

    def ref(self, value: Any, hint: str | None = None) -> str:
        """Register an external object and return its identifier in the namespace."""
        obj_id = id(value)
        if obj_id in self._by_id:
            return self._by_id[obj_id]
        base = f"{self._prefix}_{hint}" if hint else self._prefix
        idx = len(self._namespace)
        while True:
            name = f"{base}{idx}"
            if name not in self._names and name not in self._namespace:
                break
            idx += 1
        self._namespace[name] = value
        self._by_id[obj_id] = name
        self._names.add(name)
        return name

    def literal(self, value: Any) -> str:
        """Render a Python literal when safe and compact; otherwise register as an external ref."""
        if value is None or isinstance(value, (bool, int, float, bytes)):
            return repr(value)
        if isinstance(value, str):
            return repr(value)
        return self.ref(value)
