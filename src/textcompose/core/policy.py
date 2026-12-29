from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from textcompose.core.errors import NestingError
from textcompose.core.node import Block, Node
from textcompose.core.runtime.frame import NONE_CONST, Fn, Frame, normalize_empty

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class NestingMode(StrEnum):
    STRICT = "strict"
    COERCE = "coerce"
    IGNORE = "ignore"


class LimitMode(StrEnum):
    STRICT = "strict"
    TRUNCATE = "truncate"
    IGNORE = "ignore"


class NestingAction(StrEnum):
    ALLOW = "allow"
    COERCE = "coerce"


LimitCheck = Callable[[Any], None]
CoerceFn = Callable[..., Any]


def default_compile_coerced_node(
    node: Node[Any], compiler: Compiler, required_slots: dict[str, Fn] | None = None
) -> Fn:
    """Default compile-time coercion strategy: unwrap the disallowed node and compile its inner content."""
    if hasattr(node, "children"):
        if required_slots is not None and "children" in required_slots:
            return required_slots["children"]
        children: Any = node.children
        if node.effective_kind is Block:
            return compiler.compile_block_seq(children, expected_kind=Block)
        return compiler.compile_inline_seq(children, sep="")
    if hasattr(node, "content"):
        if required_slots is not None and "content" in required_slots:
            return required_slots["content"]
        content: Any = node.content
        return compiler.compile_inline_seq(content, sep="")
    return NONE_CONST


def default_coerce_node(node: Node[Any], compiler: Compiler, frame: Frame) -> Any:
    """Default coercion strategy: unwrap the disallowed node and evaluate its inner content."""
    return default_compile_coerced_node(node, compiler)(frame)


@dataclass(frozen=True, slots=True, eq=False)
class Policy:
    """Nesting rules and output limits for a target.

    A zero numeric limit means unlimited. Custom checks run after truncation,
    unless limit_mode is ``ignore``.
    """

    nesting_mode: NestingMode | str = NestingMode.STRICT
    limit_mode: LimitMode | str = LimitMode.STRICT
    max_chars: int = 0
    max_blocks: int = 0
    disallowed_inside: dict[type[Node[Any]], frozenset[type[Node[Any]]]] = field(default_factory=dict)
    coerce_rules: dict[type[Node[Any]], CoerceFn] = field(default_factory=dict)
    limits: tuple[LimitCheck, ...] = ()

    def __post_init__(self) -> None:
        if self.max_chars < 0 or self.max_blocks < 0:
            raise ValueError("Policy limits must be non-negative")
        if self.limit_mode not in ("strict", "truncate", "ignore"):
            raise ValueError(f"Unknown limit mode: {self.limit_mode!r}")
        if self.nesting_mode not in ("strict", "coerce", "ignore"):
            raise ValueError(f"Unknown nesting mode: {self.nesting_mode!r}")

    def check_nesting(self, ancestors: tuple[type[Node[Any]], ...], node: Node[Any]) -> NestingAction:
        """Check whether `node` is allowed inside the current `ancestors` stack (called at compile time)."""
        if self.nesting_mode == NestingMode.IGNORE or not ancestors or not self.disallowed_inside:
            return NestingAction.ALLOW

        node_type = type(node)
        for ancestor_cls in ancestors:
            for rule_parent, disallowed in self.disallowed_inside.items():
                if issubclass(ancestor_cls, rule_parent) and any(issubclass(node_type, bad) for bad in disallowed):
                    if self.nesting_mode == NestingMode.STRICT:
                        raise NestingError(ancestors, node_type)
                    return NestingAction.COERCE
        return NestingAction.ALLOW

    def compile_coerced_node(
        self, node: Node[Any], compiler: Compiler, required_slots: dict[str, Fn] | None = None
    ) -> Fn:
        """Compile a disallowed node into an allowed representation when `nesting_mode == 'coerce'`."""
        for cls in type(node).__mro__:
            rule = self.coerce_rules.get(cls)  # type: ignore[arg-type]
            if rule is not None:
                if required_slots:
                    return lambda f, _r=rule: normalize_empty(
                        _r(node, compiler, f, {name: fn(f) for name, fn in required_slots.items()})
                    )
                return lambda f, _r=rule: normalize_empty(_r(node, compiler, f))
        return default_compile_coerced_node(node, compiler, required_slots)

    def coerce_node(self, node: Node[Any], compiler: Compiler, frame: Frame) -> Any:
        """Transform a disallowed node into an allowed representation when `nesting_mode == 'coerce'`."""
        for cls in type(node).__mro__:
            rule = self.coerce_rules.get(cls)  # type: ignore[arg-type]
            if rule is not None:
                return rule(node, compiler, frame)
        return default_coerce_node(node, compiler, frame)

    def check_limits(self, result: Any) -> None:
        """Run all post-render limit checks against the packed root result."""
        if self.limit_mode == "ignore" or not self.limits:
            return
        for check in self.limits:
            check(result)


DEFAULT_POLICY = Policy()
