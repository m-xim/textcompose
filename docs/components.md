# Compose with nodes

Import nodes from `textcompose.nodes`. For constructor details or short aliases, see the [node source](../src/textcompose/nodes/__init__.py) and [aliases](../src/textcompose/nodes/aliases.py).

## Common node API

- `when: Lazy[bool] | None = None` — skip rendering when falsy.
- `node @ option` attaches a target option. Constructors that expose `opts=` also accept it directly. See [node options](options-and-policies.md#node-options-opts-and-).
- `.effective_kind` reports the node's current structural kind. Use [`.inline()` or `.with_kind(kind)`](#embed-a-block-or-render-a-subtree-as-text) to override it.
- `.as_(target)` embeds the result of a subtree rendered with a string target class or instance. See [embedding as text](#embed-a-block-or-render-a-subtree-as-text).
- `node | fallback` selects the first non-empty rendered result. `None`, empty strings, lists, and tuples are empty. `0` and `False` are retained. See [filter operators](python-syntax.md#combine-filters-and-nodes) for expressions with a filter operand.
- `node & condition` attaches a truthiness check. Use parentheses around comparisons and combined expressions to make Python precedence explicit. Python `and` and `or` evaluate operands immediately.
- [Composition examples](python-syntax.md#operators-compose-nodes) for grouping, conditions, and fallbacks.

## Embed a block or render a subtree as text

```python
import textcompose as tc
from textcompose import nodes as n, targets as t
from textcompose.ext import Inline

items = n.List[Inline](n.Bold("Python"), "Markdown")
print(tc.render(n.Paragraph(items), target=t.TelegramHTML))

markup = n.Bold("Ready").as_(t.GitHubFlavoredMarkdown)
print(tc.render(n.Code(markup), target=t.TelegramHTML))
```

```html
• <b>Python</b>
• Markdown
<code>**Ready**</code>
```

Use `.inline()` to lower a block to inline content while preserving its styles where supported. It is shorthand for `.with_kind(Inline)`. `Section`, `List`, `Group`, `For`, `Math`, and `Native` also accept a kind at construction time, for example `Math[Block](...)`. The kind markers are available as `Inline` and `Block` from `textcompose.ext`, or as `I` and `B` from `textcompose.nodes.aliases`.

`.as_(...)` embeds the serialized result as text, which the outer target escapes as usual. For supported string targets, see [output targets](targets.md#output-targets). To turn existing markup into nodes, use a [markup parser](targets-and-integrations.md#markup-parsing-telegramhtml-telegrammarkdownv2-md).

## Renderer reuse and caching

See [renderer caching](runtime-and-extensions.md#renderer-cache) for cache lifetime and invalidation, or [reuse the digest](getting-started.md#4-reuse-the-digest) for a runnable example.

## Runtime filters: `tc.C`, `tc.D`, `tc.L`

| Expression | Runtime value |
| --- | --- |
| `tc.C` | `ComposeFilter` rooted at the render frame. |
| `tc.D` / `tc.C.data` | Input data. Dotted access reads keys on mappings and attributes on objects. A missing mapping key stays missing even when the mapping has a method with that name. |
| `tc.L` / `tc.C.loop` | Current loop frame inside `For`. It exposes `item`, zero-based `index`, and the enclosing loop as `parent`. |
| `tc.C.env` | Extra keyword arguments passed to `render` or the renderer, available as attributes. |
| `tc.C.target` / `tc.C.format` | The current target class and instance, respectively. |
| `tc.C.draft` | Whether the render uses `draft=True`. |

See [filter examples](python-syntax.md#data-and-loop-expressions) for comparisons, collection filtering, and fallbacks. For callable content and Python template strings, see [runtime values](runtime-and-extensions.md#runtime-values).

## Structural syntax: `[...]`, `(...)`, `list`, and `dict`

### How square brackets `[...]` work on nodes

Containers such as `Doc`, `List`, and `Table` accept children in brackets, as do `If` and `For`. Use parentheses for paragraphs and inline nodes. Brackets return a copy with the new children. Supplying children in both places raises `TypeError`.

```python
n.Section("Shipping", open=False)[n.Paragraph("Delivered to ", tc.D.address)]
```

With brackets, a single non-block argument in `Section(...)` can be the title. In `If(cond)[...]`, brackets fill the true branch. For an else branch, use the [positional form](getting-started.md#2-handle-an-empty-list).

### How Python containers work inside `(...)` and `[...]`

In content positions, built-in tuples group children, lists create bulleted lists, and dictionaries create labeled fields. See the [collection example](python-syntax.md#python-collections-become-content). Tuples become block groups when any child is a block. Empty dictionaries render nothing. In a table, top-level lists and tuples describe rows.

Collections passed as render data stay data. Use [`For`](getting-started.md#1-add-a-task-list) to turn their items into content.

## Block nodes

An empty `Section` omits both its body and title. Give it `open=True` or `open=False` for details on targets that support them. See [section syntax](#how-square-brackets--work-on-nodes) and [target behavior](targets.md#target-support-matrix).

Use `Item(..., checked=True)` or `checked=False` for a checklist. A [table](targets-and-integrations.md#render-a-github-checklist) accepts tuples or lists as rows. Use `Row` and `Cell` when you need headers, alignment, or spans on a [compatible target](targets.md#target-support-matrix).

For media, buttons, draft status, or native blocks, see [Telegram Rich messages](targets.md#telegram-rich-messages). A gallery can mix declared media with a render-time loop; use `mode="blocks"` and return only `Media` nodes from the loop:

```python
n.Gallery(
    n.Media(tc.D.cover_url, kind="photo"),
    n.For(tc.D.photos, mode="blocks")[
        n.Media(tc.L.item.url, kind="photo")
    ],
    layout="collage",
)
```

Each loop result becomes another media item in the same gallery. Empty loops add no items. `For(more=...)` is not supported inside a gallery because its extra content is not media.

## Inline nodes

Use the [target support matrix](targets.md#target-support-matrix) to see which styles survive rendering. For existing styled strings or translations, see [markup parsing](targets-and-integrations.md#markup-parsing-telegramhtml-telegrammarkdownv2-md).

### Omit empty fields and wrappers

```python
import textcompose as tc
from textcompose import nodes as n

view = n.Lines(
    "Build" + n.Opt(" (", tc.D.version, ")"),
    n.Field("Tags", tc.D.tags, code=False),
)
print(tc.render(view, {"version": "2.0", "tags": ["python", "docs", "python", None]}))
print(tc.render(view, {"tags": []}))
```

```text
Build (2.0)
Tags: python, docs
Build
```

`Opt` keeps its wrapper when at least one dynamic part renders content. `Field` omits the label when its value is empty and removes empty or duplicate items from iterable values. Use `Join` or `Lines` to skip empty parts without adding a label.

### Set an explicit entity

```python
import textcompose as tc
from textcompose import nodes as n
from textcompose.targets.telegram_rich import TelegramRich

label = n.Text("Python") @ TelegramRich.entity(kind=n.EntityKind.HASHTAG, value="python")
print(tc.render(n.Paragraph(label), target=TelegramRich)["blocks"][0]["text"])
```

```text
{'type': 'hashtag', 'text': 'Python', 'hashtag': 'python'}
```

See [entity options](options-and-policies.md#built-in-telegramrich-option-factories) for the available kinds and target requirements.

## Control & loop nodes

Use [`If`](getting-started.md#2-handle-an-empty-list) for two branches, `Switch` to choose content by key, and `Group` to join children with a separator such as `Divider()`.

### Limit a loop and show the remaining count

```python
import textcompose as tc
from textcompose import nodes as n

view = n.For(tc.D.tasks, limit=2, more=lambda count: f"+{count} more")[
    tc.L.index + 1, ". ", tc.L.item
]
print(tc.render(view, {"tasks": ["Review", "Ship", "Report"]}))
```

```text
1. Review
2. Ship
+1 more
```

`mode="lines"` joins iterations inside one paragraph and accepts `sep=`. `mode="list"` creates list items and supports `ordered=True`. `mode="blocks"` emits each iteration's blocks with the target's block separator. An inline kind renders lines regardless of `mode`. Use a nonnegative `limit` to cap iterations. The `more` row can read the remaining count as `tc.L.item` or accept it as its callable argument. Use [`tc.L.parent`](#runtime-filters-tcc-tcd-tcl) to read the outer item in a nested loop.
