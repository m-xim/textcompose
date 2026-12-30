from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Final, Self

from textcompose.core.node import Block, Container, Content, Inline, Kind, Lazy, Node, clone_node
from textcompose.core.runtime.frame import NONE_CONST, Const, Fn, Frame
from textcompose.core.structure import infer_structural_kinds
from textcompose.nodes.loop import For

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler

__all__ = ["For", "Group", "If", "Switch"]


class Group[K: Kind = Inline](Container[K, Kind], dual_kind=True):
    """Group inline content or blocks without adding a document-level wrapper."""

    _addition_group: bool = False

    def __init__(
        self, *children: Content[Any], sep: Lazy[str] | Node[Block] | None = None, when: Lazy[bool] | None = None
    ) -> None:
        super().__init__(when=when)
        self.children: Final = children
        self.sep: Final = sep

    @property
    def effective_kind(self) -> type[Kind]:
        if self._kind_override is not None:
            return self._kind_override
        return Block if any(Block in infer_structural_kinds(child) for child in self.children) else Inline

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if self.effective_kind is Block:
            if self.sep is None:
                return compiler.compile_block_seq(self.children, expected_kind=Block)
            children = compiler.compile_children(self.children, expected_kind=Block)
            sep = compiler.compile_child(self.sep, expected_kind=Block)
            has_native = bool(compiler.fmt.native_types)

            def grouped(frame: Frame) -> Any:
                values = [value for child in children if (value := child(frame)) is not None]
                if not values:
                    return None
                separator = sep(frame) if len(values) > 1 else None
                blocks: list[Any] = []
                for index, value in enumerate(values):
                    if index and separator is not None:
                        blocks.append(separator)
                    if not has_native and isinstance(value, list):
                        blocks.extend(value)
                    else:
                        blocks.append(value)
                normalized = compiler.normalize_block_stream(blocks)
                return compiler.fmt.join_blocks(normalized) if normalized else None

            return compiler.fold(grouped, *children, sep)
        inlined_block = compiler.inline_mode and self._kind_override is Inline
        expected = Block if inlined_block else Inline
        if self.sep is not None:
            return compiler.compile_inline_join(self.children, self.sep, expected_kind=expected)
        has_block = inlined_block and any(Block in infer_structural_kinds(c) for c in self.children)
        return compiler.compile_inline_seq(self.children, sep="\n" if has_block else "", expected_kind=expected)


class If[K: Kind](Node[K]):
    """Conditional node supporting both `If(cond, then, otherwise)` and `If(cond)[a, b]`."""

    def __init__(
        self,
        condition: Lazy[Any],
        then: Content[K] = None,
        otherwise: Content[K] = None,
        /,
        *,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.condition: Final = condition
        self.then: Final = then
        self.otherwise: Final = otherwise
        self._bracket_children: tuple[Content[K], ...] | None = None

    def __getitem__(self, items: Content[K] | tuple[Content[K], ...]) -> Self:
        if self.then is not None or self.otherwise is not None or self._bracket_children is not None:
            raise TypeError("If: cannot pass branches in both (...) and [...]")
        body = items if isinstance(items, tuple) else (items,)
        return clone_node(self, _bracket_children=body)

    @property
    def effective_kind(self) -> type[Kind] | None:
        ek = super().effective_kind
        if ek is not None:
            return ek

        branches: tuple[Any, ...] = (
            self._bracket_children if self._bracket_children is not None else (self.then, self.otherwise)
        )
        kinds: set[type[Kind]] = set()
        for b in branches:
            kinds |= infer_structural_kinds(b)
        if Block in kinds:
            return Block
        if len(kinds) == 1:
            return next(iter(kinds))
        return None

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        cond_fn = compiler.compile_raw(self.condition)

        def compile_then() -> Fn:
            if self._bracket_children is not None:
                has_block = any(Block in infer_structural_kinds(child) for child in self._bracket_children)
                if has_block and not compiler.inline_mode:
                    return compiler.compile_block_seq(self._bracket_children, expected_kind=Block)
                return compiler.compile_inline_seq(self._bracket_children, sep="")
            return compiler.compile_child(self.then, expected_kind=None) if self.then is not None else NONE_CONST

        def compile_else() -> Fn:
            if self._bracket_children is not None or self.otherwise is None:
                return NONE_CONST
            return compiler.compile_child(self.otherwise, expected_kind=None)

        if isinstance(cond_fn, Const):
            return compile_then() if bool(cond_fn.value) else compile_else()

        then_fn = compile_then()
        else_fn = compile_else()
        if (
            isinstance(then_fn, Const)
            and then_fn.value is None
            and isinstance(else_fn, Const)
            and else_fn.value is None
        ):
            return NONE_CONST

        return lambda frame: then_fn(frame) if bool(cond_fn(frame)) else else_fn(frame)


class Switch[K: Kind](Node[K]):
    """Multi-way branch dispatch on an evaluated value."""

    def __init__(
        self,
        expr: Lazy[Any],
        cases: Mapping[Any, Content[K]],
        *,
        default: Content[K] = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.expr: Final = expr
        self.cases: Final = cases
        self.default: Final = default

    @property
    def effective_kind(self) -> type[Kind] | None:
        ek = super().effective_kind
        if ek is not None:
            return ek

        kinds: set[type[Kind]] = set()
        for b in (*self.cases.values(), self.default):
            kinds |= infer_structural_kinds(b)
        if Block in kinds:
            return Block
        if len(kinds) == 1:
            return next(iter(kinds))
        return None

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        key_fn = compiler.compile_raw(self.expr)
        if isinstance(key_fn, Const):
            branch = self.cases.get(key_fn.value, self.default)
            return compiler.compile_child(branch, expected_kind=None) if branch is not None else NONE_CONST
        compiled_cases: dict[Any, Fn] = {
            k: compiler.compile_child(v, expected_kind=None) for k, v in self.cases.items()
        }
        default_fn: Fn = (
            compiler.compile_child(self.default, expected_kind=None) if self.default is not None else NONE_CONST
        )

        return lambda frame: compiled_cases.get(key_fn(frame), default_fn)(frame)
