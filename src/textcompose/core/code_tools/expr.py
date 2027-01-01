from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from textcompose.core.code_tools.scope import CodeScope


class Expr:
    """Base class for typed Python expression builders."""

    __slots__ = ()
    __hash__ = object.__hash__

    def to_source(self, scope: CodeScope) -> str:
        raise NotImplementedError

    def attr(self, name: str) -> Attr:
        return Attr(self, name)

    def item(self, key: Expr | Any) -> Item:
        return Item(self, ensure_expr(key))

    def call(self, *args: Expr | Any, **kwargs: Expr | Any) -> Call:
        return Call(self, tuple(ensure_expr(a) for a in args), tuple((k, ensure_expr(v)) for k, v in kwargs.items()))

    def eq(self, other: Expr | Any) -> Compare:
        return Compare(self, "==", ensure_expr(other))

    def ne(self, other: Expr | Any) -> Compare:
        return Compare(self, "!=", ensure_expr(other))

    def __lt__(self, other: object) -> Compare:
        return Compare(self, "<", ensure_expr(other))

    def __le__(self, other: object) -> Compare:
        return Compare(self, "<=", ensure_expr(other))

    def __gt__(self, other: object) -> Compare:
        return Compare(self, ">", ensure_expr(other))

    def __ge__(self, other: object) -> Compare:
        return Compare(self, ">=", ensure_expr(other))

    def is_(self, other: object) -> Compare:
        return Compare(self, "is", ensure_expr(other))

    def is_not(self, other: object) -> Compare:
        return Compare(self, "is not", ensure_expr(other))

    def and_(self, other: Expr | Any) -> BoolOp:
        return BoolOp("and", (self, ensure_expr(other)))

    def or_(self, other: Expr | Any) -> BoolOp:
        return BoolOp("or", (self, ensure_expr(other)))

    def not_(self) -> UnaryOp:
        return UnaryOp("not ", self)


def ensure_expr(value: Expr | Any) -> Expr:
    if isinstance(value, Expr):
        return value
    return Lit(value)


@dataclass(frozen=True, slots=True)
class Var(Expr):
    name: str

    def to_source(self, scope: CodeScope) -> str:
        return self.name


@dataclass(frozen=True, slots=True)
class Lit(Expr):
    value: Any

    def to_source(self, scope: CodeScope) -> str:
        return scope.literal(self.value)


@dataclass(frozen=True, slots=True)
class ConstRef(Expr):
    value: Any
    hint: str | None = None

    def to_source(self, scope: CodeScope) -> str:
        return scope.ref(self.value, hint=self.hint)


@dataclass(frozen=True, slots=True)
class RawExpr(Expr):
    source: str

    def to_source(self, scope: CodeScope) -> str:
        return self.source


@dataclass(frozen=True, slots=True)
class Attr(Expr):
    obj: Expr
    name: str

    def to_source(self, scope: CodeScope) -> str:
        return f"{self.obj.to_source(scope)}.{self.name}"


@dataclass(frozen=True, slots=True)
class Item(Expr):
    obj: Expr
    key: Expr

    def to_source(self, scope: CodeScope) -> str:
        return f"{self.obj.to_source(scope)}[{self.key.to_source(scope)}]"


@dataclass(frozen=True, slots=True)
class Call(Expr):
    func: Expr
    args: tuple[Expr, ...] = ()
    kwargs: tuple[tuple[str, Expr], ...] = ()

    def to_source(self, scope: CodeScope) -> str:
        parts = [a.to_source(scope) for a in self.args]
        parts.extend(f"{k}={v.to_source(scope)}" for k, v in self.kwargs)
        return f"{self.func.to_source(scope)}({', '.join(parts)})"


@dataclass(frozen=True, slots=True)
class UnaryOp(Expr):
    op: str
    operand: Expr

    def to_source(self, scope: CodeScope) -> str:
        return f"({self.op}{self.operand.to_source(scope)})"


@dataclass(frozen=True, slots=True)
class BinOp(Expr):
    left: Expr
    op: str
    right: Expr

    def to_source(self, scope: CodeScope) -> str:
        return f"({self.left.to_source(scope)} {self.op} {self.right.to_source(scope)})"


@dataclass(frozen=True, slots=True)
class Compare(Expr):
    left: Expr
    op: str
    right: Expr

    def to_source(self, scope: CodeScope) -> str:
        return f"({self.left.to_source(scope)} {self.op} {self.right.to_source(scope)})"


@dataclass(frozen=True, slots=True)
class BoolOp(Expr):
    op: str
    values: tuple[Expr, ...]

    def to_source(self, scope: CodeScope) -> str:
        joined = f" {self.op} ".join(v.to_source(scope) for v in self.values)
        return f"({joined})"


@dataclass(frozen=True, slots=True)
class IfExp(Expr):
    test: Expr
    body: Expr
    orelse: Expr

    def to_source(self, scope: CodeScope) -> str:
        return f"({self.body.to_source(scope)} if {self.test.to_source(scope)} else {self.orelse.to_source(scope)})"


@dataclass(frozen=True, slots=True)
class ListExpr(Expr):
    items: tuple[Expr, ...]

    def to_source(self, scope: CodeScope) -> str:
        return f"[{', '.join(i.to_source(scope) for i in self.items)}]"


@dataclass(frozen=True, slots=True)
class TupleExpr(Expr):
    items: tuple[Expr, ...]

    def to_source(self, scope: CodeScope) -> str:
        if len(self.items) == 1:
            return f"({self.items[0].to_source(scope)},)"
        return f"({', '.join(i.to_source(scope) for i in self.items)})"


@dataclass(frozen=True, slots=True)
class DictExpr(Expr):
    items: tuple[tuple[Expr, Expr], ...]

    def to_source(self, scope: CodeScope) -> str:
        pairs = (f"{k.to_source(scope)}: {v.to_source(scope)}" for k, v in self.items)
        return f"{{{', '.join(pairs)}}}"
