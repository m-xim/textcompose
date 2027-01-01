from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum, auto
from typing import TYPE_CHECKING, Self

from textcompose.core.node import Block, Content, Inline, Kind, Lazy, Node, clone_node
from textcompose.core.runtime.frame import Fn, Frame
from textcompose.nodes.inline import Bold

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class TreeLayout(Enum):
    DOWN = auto()
    ELBOW = auto()


@dataclass(frozen=True, slots=True)
class TreeStyle:
    """Box-drawing characters used by `Tree`."""

    vertical: str = "│"
    branch: str = "├"
    last: str = "└"
    top: str = "┌"
    horizontal: str = "──"
    spacing: str = " "
    bold: bool = False


class TreeStylePreset(Enum):
    UNICODE = TreeStyle()
    ASCII = TreeStyle(vertical="|", branch="+", last="+", top="+", horizontal="--")
    ASCII_BACKTICK = TreeStyle(vertical="|", branch="+", last="`", top="+", horizontal="--")
    PIPE_ASCII = TreeStyle(vertical="|", branch="|", last="+", top="|", horizontal="--")
    HEAVY = TreeStyle(vertical="┃", branch="┣", last="┗", top="┏", horizontal="━━")
    DOUBLE = TreeStyle(vertical="║", branch="╠", last="╚", top="╔", horizontal="══")
    ROUNDED = TreeStyle(vertical="│", branch="├", last="╰", top="╭", horizontal="──")
    MIXED_VERTICAL = TreeStyle(vertical="║", branch="╟", last="╙", top="╓", horizontal="──")
    MIXED_HORIZONTAL = TreeStyle(vertical="│", branch="╞", last="╘", top="╒", horizontal="══")
    BLANK = TreeStyle(vertical=" ", branch=" ", last=" ", top=" ", horizontal=" ")


@dataclass(frozen=True, slots=True)
class _TreeFns:
    content: Fn
    when: Fn | None
    style: TreeStyle | None
    children: tuple[_TreeFns, ...]


@dataclass(frozen=True, slots=True)
class _VisibleTree:
    content: object
    style: TreeStyle | None
    children: tuple[_VisibleTree, ...]


class Tree[K: Kind = Block](Node[K], dual_kind=True):
    """One tree node, used for both the root and its recursive children.

    `TreeLayout.DOWN` leaves the root above its children. `TreeLayout.ELBOW` joins
    the root to the child branch with a corner. `style` overrides connector
    characters for this node and its subtree.
    """

    def __init__(
        self,
        label: Content[Inline],
        *children: Self,
        layout: TreeLayout | None = None,
        style: TreeStyle | TreeStylePreset | None = None,
        indent: int | None = None,
        show_root: bool = True,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        if layout is not None and not isinstance(layout, TreeLayout):
            raise TypeError("Tree.layout must be a TreeLayout")
        if indent is not None and (not isinstance(indent, int) or indent < 0):
            raise ValueError("Tree.indent must be a non-negative integer")
        if style is not None and not isinstance(style, (TreeStyle, TreeStylePreset)):
            choices = ", ".join(f"TreeStylePreset.{preset.name}" for preset in TreeStylePreset)
            raise TypeError(f"Tree.style must be a TreeStyle or one of {choices}")
        if not all(isinstance(child, Tree) for child in children):
            raise TypeError("Tree children must be Tree nodes")
        if not isinstance(show_root, bool):
            raise TypeError("Tree.show_root must be a bool")
        if not show_root and layout is TreeLayout.ELBOW:
            raise ValueError("Tree.show_root=False requires the DOWN layout")

        self.label = label
        self.children = children
        self.layout = layout
        self.style = style
        self.indent = indent
        self.show_root = show_root

    def __getitem__(self, items: Self | Sequence[Self]) -> Self:
        if self.children:
            raise TypeError("Tree: cannot pass children in both (...) and [...]")
        children = (items,) if isinstance(items, Tree) else tuple(items)
        if not all(isinstance(child, Tree) for child in children):
            raise TypeError("Tree[...] accepts only Tree nodes")
        return clone_node(self, children=children)

    def compile(self, compiler: Compiler) -> Fn:
        def compile_item(item: Tree, *, root: bool = False) -> _TreeFns:
            if not root and item.layout is not None:
                raise ValueError("Tree.layout can only be set on the root")
            if not root and item.indent is not None:
                raise ValueError("Tree.indent can only be set on the root")
            if not root and not item.show_root:
                raise ValueError("Tree.show_root can only be set on the root")
            style = item.style.value if isinstance(item.style, TreeStylePreset) else item.style
            return _TreeFns(
                content=compiler.compile_inline_seq(item.label if isinstance(item.label, tuple) else (item.label,)),
                when=compiler.compile_raw(item.when) if item.when is not None else None,
                style=style,
                children=tuple(compile_item(child) for child in item.children),
            )

        root = compile_item(self, root=True)
        escape = compiler.fmt.escape
        join_inline = compiler.fmt.join_inline
        newline = escape("\n")

        # Connector text is static, even though the last visible child is not.
        # Compile each styled connector once so every target applies its own
        # Bold renderer (Plain, for example, renders it as ordinary text).
        bold_connectors: dict[str, Fn] = {}

        def compile_connectors(item: _TreeFns, inherited: TreeStyle) -> None:
            style = item.style or inherited
            if style.bold:
                for text in (
                    style.vertical,
                    style.top + style.horizontal,
                    style.branch + style.horizontal,
                    style.last + style.horizontal,
                ):
                    if text and text not in bold_connectors:
                        bold_connectors[text] = compiler.compile_child(Bold(text), expected_kind=Inline)
            for child in item.children:
                compile_connectors(child, style)

        compile_connectors(root, TreeStylePreset.UNICODE.value)

        def connector(text: str, style: TreeStyle, frame: Frame) -> object:
            if style.bold and text:
                return bold_connectors[text](frame)
            return escape(text)

        def visible(item: _TreeFns, frame: Frame, *, hidden_root: bool = False) -> _VisibleTree | None:
            if item.when is not None and not bool(item.when(frame)):
                return None
            content = item.content(frame)
            if content is None and not hidden_root:
                return None
            children = tuple(child for compiled in item.children if (child := visible(compiled, frame)) is not None)
            if hidden_root and not children:
                return None
            return _VisibleTree(content, item.style, children)

        def render_tree(frame: Frame) -> object | None:
            tree_root = visible(root, frame, hidden_root=not self.show_root)
            if tree_root is None:
                return None

            lines: list[object] = []
            has_children = bool(tree_root.children)
            root_style = tree_root.style or TreeStylePreset.UNICODE.value
            layout = self.layout or TreeLayout.DOWN
            indent = self.indent if self.indent is not None else 2
            root_rail: list[object] = []
            if self.show_root:
                root_prefix: list[object] = []
                if layout is TreeLayout.ELBOW and has_children:
                    root_prefix = [
                        connector(root_style.top + root_style.horizontal, root_style, frame),
                        escape(root_style.spacing),
                    ]
                    root_rail = [connector(root_style.vertical, root_style, frame), escape(" " * indent)]
                lines.append(join_inline([*root_prefix, tree_root.content]))

            def draw_children(
                children: tuple[_VisibleTree, ...],
                ancestors: tuple[tuple[bool, TreeStyle], ...],
                parent_style: TreeStyle,
            ) -> None:
                for index, child in enumerate(children):
                    is_last = index == len(children) - 1
                    prefix = [*root_rail]
                    for ancestor_is_last, ancestor_style in ancestors:
                        if ancestor_is_last:
                            prefix.append(escape(" " * (indent + 1)))
                        else:
                            prefix.extend(
                                (connector(ancestor_style.vertical, ancestor_style, frame), escape(" " * indent))
                            )
                    child_style = child.style or parent_style
                    branch = child_style.last if is_last else child_style.branch
                    line = join_inline(
                        [
                            *prefix,
                            connector(branch + child_style.horizontal, child_style, frame),
                            escape(child_style.spacing),
                            child.content,
                        ]
                    )
                    lines.append(line)
                    draw_children(child.children, (*ancestors, (is_last, child_style)), child_style)

            draw_children(tree_root.children, (), root_style)
            result = join_inline(lines, newline)
            if self.effective_kind is Inline or compiler.inline_mode:
                return result
            return compiler.fmt.wrap_auto_paragraph(result)

        return render_tree
