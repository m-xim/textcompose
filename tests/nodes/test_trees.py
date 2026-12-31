import pytest

from textcompose import render
from textcompose.core.errors import RenderError
from textcompose.nodes import Bold, Tree, TreeLayout, TreeStyle, TreeStylePreset
from textcompose.targets.plain import Plain


def _sample_tree(*, layout: TreeLayout | None = None) -> Tree:
    return Tree(
        "root",
        Tree("alpha", Tree("leaf")),
        Tree("beta"),
        layout=layout,
    )


def test_tree_renders_nested_branches() -> None:
    assert render(_sample_tree(), target=Plain) == "root\n├── alpha\n│  └── leaf\n└── beta"


def test_tree_label_accepts_multiple_inline_parts() -> None:
    tree = Tree((Bold("root"), " label"), Tree("child"))

    assert render(tree, target=Plain) == "root label\n└── child"


def test_tree_supports_bracket_and_variable_children() -> None:
    children = [Tree("alpha", Tree("leaf")), Tree("beta")]

    bracket_tree = Tree(label="root")[children]
    positional_tree = Tree("root", *children)

    assert render(bracket_tree, target=Plain) == "root\n├── alpha\n│  └── leaf\n└── beta"
    assert render(positional_tree, target=Plain) == "root\n├── alpha\n│  └── leaf\n└── beta"

    with pytest.raises(TypeError, match="cannot pass children in both"):
        Tree("root", *children)[children]


def test_elbow_layout_connects_root_to_its_children() -> None:
    tree = _sample_tree(layout=TreeLayout.ELBOW)
    assert render(tree, target=Plain) == "┌── root\n│  ├── alpha\n│  │  └── leaf\n│  └── beta"


def test_tree_accepts_custom_connector_style() -> None:
    tree = Tree(
        "root",
        Tree("alpha"),
        Tree("beta"),
        style=TreeStyle(horizontal=""),
    )

    assert render(tree, target=Plain) == "root\n├ alpha\n└ beta"


def test_tree_style_can_be_overridden_for_one_subtree() -> None:
    tree = Tree(
        "root",
        Tree("alpha", Tree("leaf"), style=TreeStylePreset.HEAVY),
        Tree("beta"),
    )

    assert render(tree, target=Plain) == "root\n┣━━ alpha\n┃  ┗━━ leaf\n└── beta"


def test_layout_is_root_only() -> None:
    tree = Tree("root", Tree("child", layout=TreeLayout.ELBOW))

    with pytest.raises(RenderError, match=r"Tree\.layout can only be set on the root"):
        render(tree, target=Plain)


def test_layout_and_style_presets_accept_enum_members() -> None:
    tree = Tree("root", Tree("child"), layout=TreeLayout.ELBOW, style=TreeStylePreset.HEAVY)

    assert render(tree, target=Plain) == "┏━━ root\n┃  ┗━━ child"


def test_layout_rejects_string_values() -> None:
    with pytest.raises(TypeError, match=r"Tree\.layout must be a TreeLayout"):
        Tree("root", layout="elbow")
