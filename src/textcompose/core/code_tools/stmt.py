from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from textcompose.core.code_tools.expr import Expr, ensure_expr
from textcompose.core.code_tools.scope import CodeScope


def _indent(level: int) -> str:
    return "    " * level


class Stmt:
    """Base class for typed Python statement builders."""

    __slots__ = ()

    def to_lines(self, scope: CodeScope, level: int = 0) -> list[str]:
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class Pass(Stmt):
    def to_lines(self, scope: CodeScope, level: int = 0) -> list[str]:
        return [f"{_indent(level)}pass"]


@dataclass(frozen=True, slots=True)
class ExprStmt(Stmt):
    value: Expr

    def to_lines(self, scope: CodeScope, level: int = 0) -> list[str]:
        return [f"{_indent(level)}{self.value.to_source(scope)}"]


@dataclass(frozen=True, slots=True)
class Assign(Stmt):
    target: str
    value: Expr

    def to_lines(self, scope: CodeScope, level: int = 0) -> list[str]:
        return [f"{_indent(level)}{self.target} = {self.value.to_source(scope)}"]


@dataclass(frozen=True, slots=True)
class Return(Stmt):
    value: Expr | None = None

    def to_lines(self, scope: CodeScope, level: int = 0) -> list[str]:
        if self.value is None:
            return [f"{_indent(level)}return"]
        return [f"{_indent(level)}return {self.value.to_source(scope)}"]


@dataclass(frozen=True, slots=True)
class Raise(Stmt):
    exc: Expr | None = None
    cause: Expr | None = None

    def to_lines(self, scope: CodeScope, level: int = 0) -> list[str]:
        if self.exc is None:
            return [f"{_indent(level)}raise"]
        if self.cause is None:
            return [f"{_indent(level)}raise {self.exc.to_source(scope)}"]
        return [f"{_indent(level)}raise {self.exc.to_source(scope)} from {self.cause.to_source(scope)}"]


@dataclass(frozen=True, slots=True)
class If(Stmt):
    test: Expr
    body: tuple[Stmt, ...]
    orelse: tuple[Stmt, ...] = ()

    def to_lines(self, scope: CodeScope, level: int = 0) -> list[str]:
        lines = [f"{_indent(level)}if {self.test.to_source(scope)}:"]
        if self.body:
            for s in self.body:
                lines.extend(s.to_lines(scope, level + 1))
        else:
            lines.append(f"{_indent(level + 1)}pass")
        if self.orelse:
            lines.append(f"{_indent(level)}else:")
            for s in self.orelse:
                lines.extend(s.to_lines(scope, level + 1))
        return lines


@dataclass(frozen=True, slots=True)
class For(Stmt):
    target: str
    iter_expr: Expr
    body: tuple[Stmt, ...]

    def to_lines(self, scope: CodeScope, level: int = 0) -> list[str]:
        lines = [f"{_indent(level)}for {self.target} in {self.iter_expr.to_source(scope)}:"]
        if self.body:
            for s in self.body:
                lines.extend(s.to_lines(scope, level + 1))
        else:
            lines.append(f"{_indent(level + 1)}pass")
        return lines


@dataclass(frozen=True, slots=True)
class Try(Stmt):
    body: tuple[Stmt, ...]
    except_type: Expr | None = None
    except_name: str | None = None
    handler: tuple[Stmt, ...] = ()
    finally_body: tuple[Stmt, ...] = ()

    def to_lines(self, scope: CodeScope, level: int = 0) -> list[str]:
        lines = [f"{_indent(level)}try:"]
        if self.body:
            for s in self.body:
                lines.extend(s.to_lines(scope, level + 1))
        else:
            lines.append(f"{_indent(level + 1)}pass")
        if self.handler:
            header = f"{_indent(level)}except"
            if self.except_type is not None:
                header += f" {self.except_type.to_source(scope)}"
                if self.except_name is not None:
                    header += f" as {self.except_name}"
            lines.append(f"{header}:")
            for s in self.handler:
                lines.extend(s.to_lines(scope, level + 1))
        if self.finally_body:
            lines.append(f"{_indent(level)}finally:")
            for s in self.finally_body:
                lines.extend(s.to_lines(scope, level + 1))
        return lines


def assign(target: str, value: Expr | Any) -> Assign:
    return Assign(target, ensure_expr(value))


def ret(value: Expr | Any | None = None) -> Return:
    return Return(None if value is None else ensure_expr(value))
