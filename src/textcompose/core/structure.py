from typing import Any

from textcompose.core.node import Block, Inline, Kind, Node
from textcompose.core.schema import SlotRole


def infer_node_kinds(node: Node[Any]) -> set[type[Kind]]:
    """Use a node's effective kind or infer the kinds from its child slots."""
    if (kind := node.effective_kind) is not None:
        return {kind}
    kinds: set[type[Kind]] = set()
    for slot_name, spec in type(node).schema.items():
        if spec.role is SlotRole.PARAM:
            continue
        raw = getattr(node, slot_name)
        children = raw if spec.role in (SlotRole.CHILDREN, SlotRole.ITEMS) else (raw,)
        for child in children:
            kinds |= infer_structural_kinds(child)
    return kinds


def structural_node(value: Any) -> Any:
    """Interpret built-in containers in content positions as document structure."""
    if type(value) is list:
        # Structural wrappers import Node and this module, so resolve them only when normalization is requested.
        from textcompose.nodes.blocks import List

        return List(*(structural_node(item) for item in value))
    if type(value) is tuple:
        # Control nodes import structural inference, so resolve Group only for tuple normalization.
        from textcompose.nodes.control import Group

        return Group(*(structural_node(item) for item in value))
    if type(value) is dict:
        # Dict normalization composes three node types whose packages depend on this module.
        from textcompose.nodes.blocks import Paragraph
        from textcompose.nodes.control import Group
        from textcompose.nodes.inline import Field

        return Group(*(Paragraph(Field(label, item)) for label, item in value.items()))
    return value


def infer_structural_kinds(value: Any) -> set[type[Kind]]:
    """Infer kinds for a node or built-in structural value without normalizing it."""
    if isinstance(value, Node):
        return infer_node_kinds(value)
    if type(value) is list:
        return {Block}
    if type(value) is dict:
        return {Block} if value else {Inline}
    if type(value) is tuple:
        kind = Block if any(Block in infer_structural_kinds(item) for item in value) else Inline
        return {kind}
    return set()


def root_kind_of(root: Any) -> type[Kind] | None:
    """Return the single concrete `Kind` of `root` (or `None` when mixed/unknown)."""
    if isinstance(root, Node) or type(root) in (list, tuple, dict):
        inferred = infer_structural_kinds(root)
        return next(iter(inferred)) if len(inferred) == 1 else None
    return Inline
