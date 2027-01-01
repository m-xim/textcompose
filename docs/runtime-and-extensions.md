# Rendering and extensions

## Render and compile

Use `tc.render` for a single result and `tc.compile` to reuse a view across data sets. The [task digest](getting-started.md#4-reuse-the-digest) shows both. The [target choice](targets.md#output-targets) determines what the renderer returns. For exact call signatures, see the [source](../src/textcompose/api.py).

## Renderer cache

`cache=True` reuses up to eight renderer snapshots per root node, keyed by target and policy **instance identity**. Pass the same instances, or use built-in target classes and aliases that resolve to shared defaults. Compile directly or reuse a renderer when target settings vary. Keep the tree, target settings, and compilation behavior stable while caching. After a change, call `tc.clear_cache(view)` before compiling again. Previously returned renderers remain snapshots. `cache=False` bypasses the cache without clearing entries.

## Runtime values

Use positional parameter names to request render context in a callable. Template strings can interpolate filters, callables, and inline nodes:

```python
import textcompose as tc
from textcompose import nodes as n, targets as t

def currency(env):
    return env.currency

view = n.Paragraph(t"{n.Bold(tc.D.name)} · {currency}{tc.D.total:.2f}")
print(tc.render(view, {"name": "Ada & Sam", "total": 12.5}, target=t.TelegramHTML, currency="$"))
```

```html
<b>Ada &amp; Sam</b> · $12.50
```

Content callables may request `data`, `env`, `loop`, `context` (the whole frame), or `target` (the class). Zero-argument callables also work. Resolve asynchronous values before rendering. For filter expressions and loop fields, see [Python syntax](python-syntax.md#data-and-loop-expressions) and [runtime filters](components.md#runtime-filters-tcc-tcd-tcl). For string templates that read keys by name, see [`Format` and Jinja](targets-and-integrations.md#templates-and-markup-parsing).

`Frame` exposes data, `Env` (a namespace of extra keyword arguments), `Loop` or `None`, the `draft` flag, target class, and target instance (`format`). `Fn` is a callable taking a frame. `Const(value)` provides the same value for every frame and participates in constant folding.

## Errors

Import extension errors from `textcompose.ext`. `ComposeError` is their shared base.

| Error | When to look for it |
| --- | --- |
| `SchemaError` | Invalid extension slots, renderer signatures, or registrations. Also a `TypeError`. |
| `RenderError` | Content cannot be represented in the target, such as an unsupported native payload or invalid template input. |
| `ValidationError` | Base for policy violations. |
| `NestingError` | A policy forbids the node in its current ancestry. Inspect `.ancestors` and `.node_type`. |
| `LimitError` | Output exceeds a budget or configured limit check. Inspect `.limit_name`, `.actual`, and `.limit`. |

For validation modes, see [options and policies](options-and-policies.md#policies-and-limits-tcpolicy).

## Custom nodes and renderers

Define a node renderer with `@renders(TargetClass)`. A target subclass can override it with `@renders(NodeClass)`.

```python
import textcompose as tc
from textcompose.ext import Content, Inline, Node, renders
from textcompose.targets import Plain

class Badge(Node[Inline]):
    def __init__(self, label: Content[Inline]) -> None:
        super().__init__()
        self.label = label

    @renders(Plain)
    def plain(self, label):
        return f"[{label}]"

class Bracketless(Plain):
    @renders(Badge)
    def badge(self, label):
        return label.upper()

view = Badge(tc.D.status)
print(tc.render(view, {"status": "Ready"}))
print(tc.render(view, {"status": "Ready"}, target=Bracketless))
```

```text
[Ready]
READY
```

Dispatch checks target inheritance first, then node inheritance. At the same match level, the target-side renderer wins. Use `Content` for rendered children, `Items` for children rendered separately, and `Lazy` for values resolved when rendering.

Render methods use positional parameters. A parameter named like a stored constructor slot receives its evaluated value. Additional parameters can request `node`, `env`, `frame`, `compiler`, or `fmt`, unless a slot already uses that name. Annotating a parameter with an option type requests that option. Constructor slot types must be available at runtime.

### Require a slot value

Use `Annotated[..., Require()]` to omit the whole node when a required slot evaluates to `None`:

```python
from typing import Annotated

import textcompose as tc
from textcompose.ext import Inline, Lazy, Node, renders
from textcompose.targets import Plain

class Count(Node[Inline]):
    def __init__(self, value: Annotated[Lazy[int | None], tc.Require()]) -> None:
        super().__init__()
        self.value = value

    @renders(Plain)
    def plain(self, value):
        return f"Count: {value}"

renderer = tc.compile(Count(tc.D.total))
print(repr(renderer({})))
print(renderer({"total": 0}))
```

```text
''
Count: 0
```

`Require(predicate)` accepts a callable or filter. A TextCompose filter sees the slot value as `tc.D`. The default tests for `None` rather than truthiness. The slot's compiled representation determines what the predicate receives. For example, an empty content slot becomes `None`, while a string parameter can remain empty. For a parameter slot, use `Require(predicate, raw=True)` to check and pass through the unformatted value. The renderer is then responsible for escaping that parameter for its target. Required slots guard the node even when the renderer omits that argument.

### Compile computed content

Override `Node.compile` when the node needs custom evaluation or returns other nodes. Use `Compiler.map` for common value transformations:

```python
import textcompose as tc
from textcompose.ext import Inline, Node
from textcompose.targets import TelegramHTML

class UpperName(Node[Inline]):
    def compile(self, compiler, required_slots=None):
        return compiler.map(str.upper, tc.D.name)

print(tc.render(UpperName(), {"name": "Ada & Sam"}, target=TelegramHTML))
```

```html
ADA &amp; SAM
```

`map` binds raw inputs and formats the result as content. By default it skips the callback when an input is `None`. Use `call_on_empty=True` to handle missing inputs yourself, and `expected_kind=` to change the result kind. A callback can request `env` or `frame` after its input parameters.

To delegate to registered rendering, call `super().compile(compiler, required_slots)`. See the [compiler source](../src/textcompose/core/compiler/__init__.py) for the available helpers.

For a custom `compile` implementation on a node with required slots, accept the `required_slots` argument and use its compiled functions to read checked values without reevaluating them.

## Register value formatters and resolvers

On a target subclass, `@resolves(ValueType)` turns a raw expression into a frame function or constant. Use `@renders(ValueType)` to format the evaluated value:

```python
from dataclasses import dataclass

import textcompose as tc
from textcompose import nodes as n
from textcompose.ext import renders, resolves
from textcompose.targets import Plain

@dataclass(frozen=True)
class Price:
    cents: int

class CurrentPrice:
    pass

class StoreText(Plain):
    @resolves(CurrentPrice)
    def current_price(self, expression):
        return lambda frame: Price(frame.data["cents"])

    @renders(Price)
    def price(self, value, env):
        return f"{env.currency}{value.cents / 100:.2f}"

print(tc.render(n.Paragraph("Total: ", CurrentPrice()), {"cents": 1250}, target=StoreText, currency="$"))
```

```text
Total: $12.50
```

A resolver can request `compiler` as its second parameter after the expression. Value formatters accept the value alone or request `env` or `frame` as the second positional parameter. Results pass through target formatting and escaping. Rules may return nodes. For actual `str` and `bool` values only exact rules apply, and matching enum rules take priority over scalar base rules. Parameters annotated `Lazy[str]` can apply value rules to non-string input before parameter escaping.

## Custom targets

Subclass an existing target to vary supported output, or implement `Target[Out]` for a new representation. `TextFormat` provides text joining, root packing, and text limits as a base for plain-string targets; `TelegramTarget` provides the shared `Span` intermediate tree for Telegram targets. `Target` requires `escape`, `escape_param`, `join_inline`, `join_blocks`, and `pack_root`. Implement node renderers for the nodes that target supports.

```python
import textcompose as tc
from textcompose.ext import TextFormat

class Uppercase(TextFormat):
    def escape(self, text):
        return text.upper()

    def escape_param(self, text):
        return text

print(tc.render("Ready", target=Uppercase))
```

```text
READY
```

A target can declare `parse_mode`, `default_policy`, `native_types`, `supports_block_budget`, and `auto_divider_before_footer`. Extension hooks cover policy validation (`validate_policy`), intermediate-representation limits (`apply_limits`, executed before `pack_root` when budgets are configured), media inference (`detect_media_kind`), paragraph wrapping, divider rendering, and block lowering for inline output. `pack_root` receives the frame and can use it when the body is constant.

## Custom markup formats

Implement `MarkupFormat.parse` to convert a literal source to an inline node. `Markup(source, format=...)` then renders it through the usual target:

```python
import textcompose as tc
from textcompose import nodes as n, targets as t
from textcompose.ext import Markup, MarkupFormat

class LabelFormat(MarkupFormat):
    def parse(self, source):
        label, value = source.split("=", 1)
        return n.Text(n.Bold(label), ": ", value)

print(tc.render(Markup("Owner=Ada & Sam", format=LabelFormat()), target=t.TelegramHTML))
```

```html
<b>Owner</b>: Ada &amp; Sam
```

`MarkupSource` accepts a string, a lazy string or iterable of `MarkupPart`, or a supported `StringSource` node such as `Format`, `Tr`, or `Jinja`. Implement `parse_interpolated(source, values)` to support opaque substitutions. Parse the source with its placeholders intact and insert values as literal text so they cannot become markup. The base method raises when substitutions are present. See [markup parsing and translators](targets-and-integrations.md#markup-parsing-telegramhtml-telegrammarkdownv2-md) for `MarkupTranslator` and `TemplateMarkupTranslator`.

## Generated Python

Inspect `renderer.source` when debugging compile-time binding and constant folding:

```python
import textcompose as tc
from textcompose import nodes as n

renderer = tc.compile(n.Paragraph("Hello, ", tc.D.name))
print(renderer({"name": "Ada"}))
print(renderer.source is not None)
```

```text
Hello, Ada
True
```
