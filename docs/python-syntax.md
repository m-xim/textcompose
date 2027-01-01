# Python syntax in TextCompose

## Data and loop expressions

```python
import textcompose as tc
from textcompose import nodes as n

view = n.Paragraph(tc.D.tags[0], " (", tc.C.env.locale, ")")
print(tc.render(view, {"tags": ["release"]}, locale="en"))
```

```text
release (en)
```

See [runtime filters](components.md#runtime-filters-tcc-tcd-tcl) for lookup rules, loop fields, and callable content.

### Compare values at render time

```python
import textcompose as tc
from textcompose import nodes as n

view = n.If((tc.D.total > tc.D.minimum) & tc.D.active, "Ready", "Pending")
print(tc.render(view, {"total": 12, "minimum": 10, "active": True}))
print(tc.render(view, {"minimum": 10, "active": True}))
```

```text
Ready
Pending
```

Use comparison and arithmetic operators, indexing, and MagicFilter methods such as `.in_(...)`, `.contains(...)`, `.len()`, `.is_(...)`, and `.func(...)` to build expressions. Use parentheses around comparisons combined with `&`, `|`, or `~`. Pass a resolved boolean instead when using Python's own `and` or `or`.

A missing key or an out-of-range index rejects the expression. In a content slot, a rejected expression becomes empty. In a condition it is falsy. A present value of `None` is distinct from a missing key, and operations like comparing `None` with an integer may raise `RenderError`. See [runtime filter roots](components.md#runtime-filters-tcc-tcd-tcl) for access rules.

### Filter an iterable

```python
import textcompose as tc
from textcompose import nodes as n

tasks = [{"title": "Review", "active": True}, {"title": "Ship", "active": False}]
view = n.For(tc.D.tasks.extract(tc.C.active))[tc.L.item.title]
print(tc.render(view, {"tasks": tasks}))
print(tc.render(n.Text(tc.D.tasks[...].active == True), {"tasks": tasks}))
print(tc.render(n.Text(tc.D.tasks[:].active == True), {"tasks": tasks}))
```

```text
Review
True
False
```

In an `extract(...)` predicate, `tc.C` refers to each item. Use `[...]` to test whether any item matches and `[:]` to test whether all items match. Fields and filter operands evaluated within the collection test refer to each item. See [loop modes and limits](components.md#limit-a-loop-and-show-the-remaining-count) to control how selected items are rendered.

## Brackets build a view

```python
import textcompose as tc
from textcompose import nodes as n

view = n.Section("Shipping")[n.Paragraph("Delivered")]
print(tc.render(view))
```

```text
Shipping

Delivered
```

See [bracket syntax](components.md#how-square-brackets--work-on-nodes) for supported nodes and argument rules.

## Python collections become content

```python
import textcompose as tc
from textcompose import nodes as n

view = n.Doc(["Tea", "Coffee"], {"City": "London"})
print(tc.render(view))
```

```text
• Tea
• Coffee

City: London
```

See [collection conversion](components.md#how-python-containers-work-inside--and-) for nested content and table rows. To iterate over render data, use [`For`](getting-started.md#1-add-a-task-list).

## Operators compose nodes

See [node options](options-and-policies.md#node-options-opts-and-) for `@`.

### `+`: inline content and blocks

```python
import textcompose as tc
from textcompose import nodes as n, targets as t

greeting = "Hello, " + n.Bold("Ada")
view = n.Paragraph(greeting) + n.Paragraph("Welcome back.")
print(tc.render(view, target=t.TelegramHTML))
```

```html
Hello, <b>Ada</b>

Welcome back.
```

See [`Group`](components.md#control--loop-nodes) to set an explicit separator.

### `|`: fallback and `&`: condition

```python
import textcompose as tc
from textcompose import nodes as n

label = n.Text(tc.D.nickname) | "Anonymous"
admin = n.Paragraph("Admin access") & tc.D.is_admin
view = n.Paragraph(label) + admin

print(tc.render(view, {"nickname": "", "is_admin": False}))
print(tc.render(view, {"nickname": "Ada", "is_admin": True}))
```

```text
Anonymous
Ada

Admin access
```

See [node operators](components.md#common-node-api) for empty-value rules and condition grouping.

### Combine filters and nodes

```python
import textcompose as tc
from textcompose import nodes as n, targets as t

view = tc.D.nickname | n.Bold("Guest")
print(tc.render(view, {"nickname": ""}, target=t.TelegramHTML))

note = {"Status": "Active"} & tc.D.active
print(tc.render(note, {"active": True}))
```

```text
<b>Guest</b>
Status: Active
```

A filter followed by `+ node` groups the rendered value and the node. With `| node` it tries the rendered value first. For a literal tuple, list, or dictionary on the left, `content & filter` shows the corresponding group, list, or fields when the filter is truthy. See [collection conversion](components.md#how-python-containers-work-inside--and-) for how these literals become nodes.

Without a node operand, `tc.D.nickname | "Guest"` uses truthiness for ordinary fallback values, so it can also replace `0` or `False`. Use a node on the left to keep those values when rendering a fallback. For compatible integer, set, or dictionary operands, the filter applies their Python `|` operator. Comparisons and filter functions take data values as operands, so compare a filter with a scalar or another filter.

### Dictionaries as fields

```python
import textcompose as tc
from textcompose import nodes as n, targets as t

profile = n.Doc({"Name": tc.D.name, "City": tc.D.city})
print(tc.render(profile, {"name": "Ada", "city": ""}, target=t.TelegramHTML))
```

```html
<b>Name: </b><code>Ada</code>
```

Use `Field` directly to customize the separator or value formatting. See [how empty fields are handled](components.md#omit-empty-fields-and-wrappers).

### Operators without node composition behavior

Nodes currently do not define composition meanings for `-`, `*`, `/`, `//`, `%`, `**`, `^`, `~`, `<<`, or `>>`. This statement concerns node operands; Python and runtime filter expressions can give operators their own meanings. Have an idea for a useful, intuitive node operator? [Join the discussion](https://github.com/m-xim/textcompose/issues/6) and describe the syntax and expected behavior.
