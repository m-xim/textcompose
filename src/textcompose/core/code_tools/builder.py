from __future__ import annotations

import itertools
import linecache
import weakref
from collections.abc import Callable
from types import CodeType, FunctionType
from typing import Any

from textcompose.core.code_tools.scope import CodeScope
from textcompose.core.code_tools.stmt import Stmt

_FILENAME_COUNTER = itertools.count(1)
_CACHED_FN_CODES: dict[str, CodeType] = {}


def _register_linecache(filename: str, source: str) -> None:
    lines = source.splitlines(keepends=True)
    linecache.cache[filename] = (len(source), None, lines, filename)


def _clear_linecache(filename: str) -> None:
    linecache.cache.pop(filename, None)


def compile_source(source: str, filename: str) -> CodeType:
    """Compile Python source string to a ``CodeType`` object."""
    return compile(source, filename, "exec")


def _extract_fn_code(module_code: CodeType, func_name: str) -> CodeType | None:
    for const in module_code.co_consts:
        if isinstance(const, CodeType) and const.co_name == func_name:
            return const
    return None


def bind_function(
    code: CodeType,
    namespace: dict[str, Any],
    func_name: str,
    *,
    filename: str | None = None,
    source: str | None = None,
) -> Callable[..., Any]:
    """Execute ``code`` in ``namespace``, extract ``func_name``, and wire ``linecache`` cleanup."""
    if filename is not None and source is not None:
        _register_linecache(filename, source)
    local_ns: dict[str, Any] = {}
    exec(code, namespace, local_ns)  # noqa: S102
    fn: Any = local_ns[func_name]
    if source is not None:
        fn.__tc_source__ = source
    if filename is not None and source is not None:
        weakref.finalize(fn, _clear_linecache, filename)
    return fn


class FunctionBuilder:
    """Builds a Python function cleanly separating source generation, compilation, and binding."""

    __slots__ = ("body", "name", "params", "scope")

    def __init__(
        self,
        name: str = "_tc_render",
        params: tuple[str, ...] = ("frame",),
        scope: CodeScope | None = None,
    ) -> None:
        self.name = name
        self.params = params
        self.scope = scope if scope is not None else CodeScope()
        for p in params:
            self.scope.reserve(p)
        self.body: list[Stmt] = []

    def add(self, stmt: Stmt) -> None:
        self.body.append(stmt)

    def build_source(self) -> str:
        """Phase 1: Generate Python source code."""
        sig = ", ".join(self.params)
        lines = [f"def {self.name}({sig}):"]
        if not self.body:
            lines.append("    pass")
        else:
            for stmt in self.body:
                lines.extend(stmt.to_lines(self.scope, level=1))
        return "\n".join(lines) + "\n"

    def build_code(self, *, filename_prefix: str = "<textcompose>") -> tuple[CodeType, str]:
        """Generate source and return a cached ``(fn_code, source)`` pair for ``FunctionType`` binding."""
        source = self.build_source()
        fn_code = _CACHED_FN_CODES.get(source)
        if fn_code is None:
            filename = f"{filename_prefix}_{next(_FILENAME_COUNTER)}"
            _register_linecache(filename, source)
            mod_code = compile_source(source, filename)
            extracted = _extract_fn_code(mod_code, self.name)
            if extracted is None:
                raise RuntimeError(f"FunctionBuilder failed to extract code object for {self.name!r}")
            fn_code = extracted
            _CACHED_FN_CODES[source] = fn_code
        return fn_code, source

    def build(
        self,
        *,
        filename_prefix: str = "<textcompose>",
        cache_code: bool = False,
    ) -> tuple[Callable[..., Any], str]:
        """Run all 3 phases (source -> CodeType -> bound function) and return ``(fn, source)``."""
        if cache_code:
            fn_code, source = self.build_code(filename_prefix=filename_prefix)
            fn: Any = FunctionType(fn_code, dict(self.scope.namespace))
            fn.__tc_source__ = source
            return fn, source

        source = self.build_source()

        filename = f"{filename_prefix}_{next(_FILENAME_COUNTER)}"
        code = compile_source(source, filename)
        fn = bind_function(
            code,
            dict(self.scope.namespace),
            self.name,
            filename=filename,
            source=source,
        )
        return fn, source
