# Tree

## Prototype API

```python
from textcompose.nodes import Tree, TreeLayout, TreeStyle, TreeStylePreset

tree = Tree(
    "Project",
    Tree(
        "src",
        Tree(
            "textcompose",
            Tree("nodes", Tree("blocks", Tree("trees.py"))),
        ),
    ),
    Tree("tests", Tree("nodes", Tree("test_tree.py"))),
)
```

Children can be positional or bracketed. For a sequence variable, use brackets or argument expansion:

```python
children = [Tree("src"), Tree("tests")]
bracket_form = Tree("Project")[children]
positional_form = Tree("Project", *children)
```

Both forms render the same tree. Passing children both ways raises `TypeError`.

Default output (`layout=TreeLayout.DOWN`):

```text
Project
├── src
│  └── textcompose
│     └── nodes
│        └── blocks
│           └── trees.py
└── tests
   └── nodes
      └── test_tree.py
```

Elbow connecting the root to its children:

```python
Tree("Project", *tree.children, layout=TreeLayout.ELBOW)
```

```text
┌── Project
│  ├── src
│  │  └── textcompose
│  │     └── nodes
│  │        └── blocks
│  │           └── trees.py
│  └── tests
│     └── nodes
│        └── test_tree.py
```

## Configuration

- `layout`: `TreeLayout.DOWN` keeps the root on its own line; `TreeLayout.ELBOW` joins the root to its children with a corner.
- `label`: required inline content for this node. Use a tuple for multiple inline parts.
- Branch marks appear before child labels.
- `style`: one of the presets below, or a custom `TreeStyle`. The root defaults to `TreeStylePreset.UNICODE`; each child inherits its parent's style unless it sets an override.
- `indent`: number of spaces per nested level, default `2`. Set `layout` and `indent` on the root only.
- `show_root`: set to `False` on a `DOWN` layout root to render only its children. The root label may then be `None`; if no children are visible, the tree is omitted. This allows a separate heading block above the tree.
- `Tree.when`: conditional visibility. Hidden nodes are removed before the renderer selects last-child connectors.
- `label` accepts normal TextCompose inline content, so labels can be formatted per target.

- `TreeStylePreset.UNICODE`: `│`, `├──`, `└──`.
- `TreeStylePreset.ASCII`: `|`, `+--`, `+--`.
- `TreeStylePreset.ASCII_BACKTICK`: `|`, `+--`, `` `--``.
- `TreeStylePreset.PIPE_ASCII`: `|`, `|--`, `+--`.
- `TreeStylePreset.HEAVY`: `┃`, `┣━━`, `┗━━`.
- `TreeStylePreset.DOUBLE`: `║`, `╠══`, `╚══`.
- `TreeStylePreset.ROUNDED`: `│`, `├──`, `╰──`.
- `TreeStylePreset.MIXED_VERTICAL`: `║`, `╟──`, `╙──`.
- `TreeStylePreset.MIXED_HORIZONTAL`: `│`, `╞══`, `╘══`.
- `TreeStylePreset.BLANK`: connectors are invisible.

`style` changes connector characters. A node's style override applies to its connector and descendants until another node overrides it. Geometry has two controls:

- `layout` puts the root on its own row (`TreeLayout.DOWN`) or connects it to children with a corner (`TreeLayout.ELBOW`).
- `indent` sets the spacing between nested levels.

Branch marks currently appear on the left side of labels.

Use a `TreeLayout` enum member. Pass a preset as a `TreeStylePreset` member, such as `TreeStylePreset.HEAVY`, or provide a custom `TreeStyle`.

For example, the heavy preset:

```python
Tree("Project", *tree.children, style=TreeStylePreset.HEAVY)
```

```text
Project
┣━━ src
┃  ┗━━ textcompose
┗━━ tests
```

For example, override the horizontal stroke while keeping the other Unicode glyphs:

```python
Tree("Project", *tree.children, style=TreeStyle(horizontal="─"))
```

Set it to an empty string to remove the long stroke:

```python
Tree("Project", *tree.children, style=TreeStyle(horizontal=""))
```


```text
Project
├ src
│  └ textcompose
│     └ nodes
│        └ blocks
│           └ trees.py
└ tests
   └ nodes
      └ test_tree.py
```

For bold connectors followed by two spaces, for example below a separate
heading, use a custom style and omit the root:

```python
Tree(
    None,
    Tree("First field"),
    Tree("Second field"),
    style=TreeStyle(horizontal="", spacing="  ", bold=True),
    show_root=False,
)
```

The selected target controls how bold is represented. Plain text strips the
formatting. The default `spacing=" "` and `bold=False` preserve existing
styles. `spacing` and `bold` are inherited and can be overridden per subtree.


Per-node style override:

```python
Tree(
    "Project",
    Tree("src", Tree("textcompose"), style=TreeStylePreset.HEAVY),
    Tree("tests"),
)
```

```text
Project
┣━━ src
┃  ┗━━ textcompose
└── tests
```

The node is dual-kind: use it as a block in a document, or `Tree[Inline](...)` when composing it into a paragraph.

For GitHub Flavored Markdown, use the tree as a block. Markdown can collapse embedded inline newlines inside a paragraph, so inline mode does not preserve the drawn rows there.
