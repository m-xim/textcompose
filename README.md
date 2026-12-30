# TextCompose

Compose reusable messages in Python, fill them with data, and render them as plain text, Telegram HTML, Telegram MarkdownV2, GitHub Flavored Markdown, or Telegram Rich Messages.

TextCompose’s declarative message composition is inspired by [aiogram-dialog](https://github.com/Tishka17/aiogram_dialog).

> 🚧 **v2 alpha:** This version is in active development and is not published on PyPI yet. The API may change before release. Install the alpha from GitHub using the command below.

## 📦 Install

After the stable release is published to PyPI:

```bash
uv add textcompose
```

Install the current v2 alpha from GitHub:

```bash
uv add "textcompose @ git+https://github.com/m-xim/textcompose@v2"
```

Install optional features with extras:

```bash
uv add "textcompose[aiogram,jinja] @ git+https://github.com/m-xim/textcompose@v2"
```

Extras: `aiogram` (Telegram formats and Rich), `aiogram-dialog`, `aiogram-i18n`, `jinja`, `maxo`, `sulguk`.
Requires Python 3.14+.

## ⚡ First message

```python
import textcompose as tc
from textcompose import nodes as n, targets as t

view = n.Doc(
    n.H1("Profile"),
    n.Paragraph("Hello, ", n.Bold(tc.D.name), "!"),
    n.Paragraph(n.Field("City", tc.D.city)),
)
data = {"name": "Alice", "city": "Berlin"}

print(tc.render(view, data))
print(tc.render(view, data, target=t.TelegramHTML))
```

`tc.D` creates a data lookup. It supports mapping keys and object attributes. Nodes describe content; the target controls escaping, formatting, and output type.

## Short node names

Full node names are available from `textcompose.nodes`. For shorter names, import the centralized aliases module:

```python
from textcompose.nodes import aliases as a

view = a.Doc(
    a.P("Hello, ", a.Bld(tc.D.name)),
    a.Tr("notice"),
)
```

Aliases cover nodes from the `blocks`, `inline`, and `control` modules. Examples: `P` → `Paragraph`, `Bld` → `Bold`, `Mkd` → `Md`, `TMV2` → `TelegramMarkdownV2`, `THtml` → `TelegramHTML`, `Cond` → `If`, and `Loop` → `For`. Use `a.` qualification to avoid collisions between short names; for example, `a.C` is the inline `Code` node, while `tc.C` is the render environment filter.

Every public node already has a short alias. `node.as_(target)` is for rendering a subtree in another string target; it does not parse markup.

## 🧱 Compose content

### Inline text and blocks

Inline nodes format text; block nodes arrange a document:

```python
view = n.Doc(
    n.H2("Order ", n.Code(tc.D.id)),
    n.Paragraph("Status: ", n.Bold(tc.D.status)),
    n.Quote(n.Paragraph(tc.D.note)),
    n.Divider(),
    n.Footer("Updated just now"),
)
```

Common inline nodes: `Text`, `Bold`, `Italic`, `Underline`, `Strike`, `Code`, `Link`, `Spoiler`, `Mention`, `Emoji`, `Math`, `Field`, `Tr`, `Format`, `Join`, `Opt`. Common blocks: `Doc`, `Paragraph`, `Heading`/`H1`…`H6`, `Section`, `List`, `Table`, `Quote`, `CodeBlock`, `Media`, `Gallery`, `Button`, `Buttons`.

### Conditions and alternatives

Set `when=` on a node, or use `If` / `Switch` for branches:

```python
view = n.Doc(
    n.Paragraph("Admin tools", when=tc.D.is_admin),
    n.If(tc.D.paid, n.Bold("Paid"), "Free"),
    n.Switch(tc.D.status, {
        "ready": "Ready to ship",
        "held": "On hold",
    }, default="Unknown status"),
)
```

`when` must evaluate to true for a node to render. `If(condition, yes, no)` renders one branch; `Switch(value, cases, default=...)` selects by key.

### Loops

Use `For` to render each item. `tc.L.item` is the current item and `tc.L.index` is its zero-based index:

```python
view = n.For(tc.D.items)[tc.L.index + 1, ". ", n.Bold(tc.L.item.name)]
print(tc.render(view, {"items": [{"name": "Tea"}, {"name": "Coffee"}]}))
```

Set `mode="list"` to produce a list, `mode="blocks"` for multiple blocks per item, `limit=` to cap iterations, and `more=` to show a remainder message.

### Lists, fields, and tables

Python containers have structural meaning in content positions:

```python
view = n.Doc(
    {"Name": tc.D.name, "City": tc.D.city},  # labeled fields
    ["Bread", "Milk", n.Bold("Coffee")],     # bulleted list
    n.Table(
        ("Apples", 3),
        ("Pears", 2),
        headers=("Item", "Qty"),
    ),
)
```

Tuples group inline or block content without adding a wrapper. For full control, use `n.List`, `n.Item(checked=...)`, `n.Table`, `n.Row`, and `n.Cell(align=..., valign=...)`. Table support and styling vary by target.

### Composition operators

```python
greeting = "Hello, " + n.Bold(tc.D.name) + "!"       # compose in order
details = n.Paragraph(tc.D.city) & tc.D.show_details  # render only when true
label = (n.Text(tc.D.nickname) | n.Text(tc.D.name) | "Guest")  # first non-empty value
```

`+` groups content, `&` applies a condition, and `|` chooses the first non-empty rendered result. `None`, empty strings, lists, and tuples are empty; `0` and `False` are values.

## 🎨 Targets and limits

```python
from textcompose import targets as t

tc.render(view, data)                                  # Plain; default
tc.render(view, data, target=t.TelegramHTML)           # Telegram HTML
tc.render(view, data, target=t.TelegramMarkdownV2)     # Telegram MarkdownV2
tc.render(view, data, target=t.GitHubFlavoredMarkdown) # GFM
```

`TelegramHTML` and `TelegramMarkdownV2` expose `parse_mode`. Install `aiogram` for Telegram MarkdownV2 decoration and Telegram Rich. `TelegramRich` returns `aiogram.types.InputRichMessage`; Rich supports native blocks such as media and buttons. A feature may have a plain text or anchor fallback on other targets, or be unsupported.

Configure output limits with a target policy:

```python
short = t.Plain(policy=tc.Policy(max_chars=120, limit_mode="truncate"))
text = tc.render(view, data, target=short)
```

`limit_mode` is `strict` (raise `LimitError`), `truncate`, or `ignore`. Text targets accept `max_chars`; Telegram Rich accepts `max_blocks`. Zero means unlimited. Truncation may remove formatting or links depending on target.

## ♻️ Compile and reuse

`render` compiles and evaluates in one call. Keep a renderer when the same view is used repeatedly:

```python
renderer = tc.compile(view, target=t.TelegramHTML)
first = renderer({"name": "Alice"})
second = renderer({"name": "Bob"})
```

Alternatively, pass `cache=True` to `render` for a stable node tree and stable target/policy. Rebuild the tree or call `tc.clear_cache(view)` after changing compile-time inputs. A compiled renderer keeps its compiled behavior.

## 🧰 Templates and translations

### Python format strings

```python
view = n.Format("Hello, {name}! You have {count} alerts.")
print(tc.render(view, {"name": "Ada", "count": 2}))
```

### Jinja

Install `textcompose[jinja]` for `Jinja` and `JinjaTemplate`:

```python
from jinja2 import Environment

view = n.Jinja("Hello, {{ name }}!", environment=Environment())
print(tc.render(view, {"name": "Ada"}))
```

`JinjaTemplate` loads a named template from the environment's loader. Text mode escapes the result for the selected target; `markup="html"` requires an HTML target. Async environments are not supported.

### Translations

Pass a translator as a render keyword argument. It must provide `get(key, **params)` or be callable:

```python
view = n.Tr("greeting", name=tc.D.name)
text = tc.render(view, {"name": "Ada"}, i18n=translator)
```

## 📲 Telegram Rich and integrations

### Telegram Rich

```python
from textcompose.targets.telegram_rich import TelegramRich

view = n.Doc(
    n.Paragraph("Your photo"),
    n.Media(tc.D.photo, caption=tc.D.caption),
    n.Buttons(n.Button("Open", url=tc.D.url)),
)
message = tc.render(view, data, target=TelegramRich)
await bot.send_rich_message(chat_id=chat_id, rich_message=message)
```

Attach `MediaOpts` or `ButtonOpts` from `textcompose.targets.telegram_rich.extensions` for Telegram-specific options. Use `n.Native(aiogram_model, **fields)` when a Rich block is not covered by a built-in node. `n.Thinking` is available for draft messages (`renderer(data, draft=True)`).

### Framework adapters

| Extra | Entry point | Use |
| --- | --- | --- |
| `aiogram-dialog` | `textcompose.integrations.aiogram_dialog.ComposeText` | TextCompose view as a dialog text widget |
| `aiogram-i18n` | `textcompose.integrations.aiogram_i18n.AiogramI18n` | `I18nContext` adapter for `n.Tr(...)` and markup translations |
| `maxo` | `textcompose.integrations.maxo.ComposeText` | View in maxo windows and button labels |
| `sulguk` | `textcompose.integrations.sulguk.SulgukHTML` | HTML with Telegram text entities through Sulguk middleware |

Dialog adapters render strings, not Telegram Rich. Pass framework services through the render environment; `tc.C.env` exposes those values to filters.

`n.Tr` renders plain text from any callable or `.get(key, **params)` translator (including `I18nContext`) and escapes the result for the output target. Wrap `I18nContext` in `AiogramI18n(i18n)` when parsing markup translations (`n.TelegramHTML(n.Tr(...))`, `n.TelegramMarkdownV2(n.Tr(...))`, `n.Md(n.Tr(...))`).

Markup parsers can take `Tr`, `Format`, or any `Lazy` iterable of `MarkupPart` (`str | tuple[str, bool]`, where `(text, False)` marks an unescaped literal value):

```python
from textcompose.integrations.aiogram_i18n import AiogramI18n

view = n.TelegramHTML(n.Tr("welcome", name=tc.D.name))
view = n.TelegramMarkdownV2(n.Format("Hello, *{name}*!"))
```

Template text supplies markup. For a rendered-string backend, escape dynamic values in the template before they are joined with markup. TextCompose parses that completed string into nodes; targets then serialize the parsed structure. Interpolation into markup syntax such as HTML tag or attribute names is unsupported. `Tr` markup sources do not accept node-valued parameters.

URL interpolation preserves the supplied characters; it does not percent-encode URL components. Build URLs with `urllib.parse.urlencode` or another URL builder before passing the complete URL as a parameter.

For example, with `welcome = Hello, <b>{ QUOTE($name, parse_mode: "HTML") }</b>!` in FTL, a name of `<Ada>` renders as `Hello, <b>&lt;Ada&gt;</b>!` with `t.TelegramHTML`. With `TelegramRich`, it becomes a paragraph containing `"Hello, "`, `RichTextBold(text="<Ada>")`, and `"!"`.

String targets return final, escaped Telegram text. Pass the rendered string directly to Telegram with the matching parse mode; do not apply `QUOTE`, `html.quote`, or another Markdown escape afterward:

```python
adapter = AiogramI18n(i18n)
html_text = tc.render(view, data, target=t.TelegramHTML, i18n=adapter)
await message.answer(html_text, parse_mode="HTML")

markdown_v2_text = tc.render(md_view, data, target=t.TelegramMarkdownV2, i18n=adapter)
await message.answer(markdown_v2_text, parse_mode="MarkdownV2")
```

`TelegramRich` returns structured rich-text objects rather than a string; pass those to Telegram's rich-message method.

For `aiogram-i18n` Fluent cores, use the built-in `QUOTE` function in FTL for every dynamic text value inside markup:

```ftl
welcome = Hello, <b>{ QUOTE($name, parse_mode: "HTML") }</b>!
welcome-md = Hello, **{ QUOTE($name, parse_mode: "Markdown") }**!
status = { $role ->
    [admin] <b>{ QUOTE($name, parse_mode: "HTML") }</b>
   *[other] Hello, { QUOTE($name, parse_mode: "HTML") }
    }
```

Fluent selectors still receive original parameter values; `QUOTE` runs only in the selected output pattern. aiogram-i18n registers `QUOTE` by default when text decorations are enabled (`use_td=True`). If disabled, add `td.functions` from `aiogram_i18n.utils.text_decorator` to the Fluent core's `functions` mapping. Use `"HTML"` for HTML and `"Markdown"` for Markdown escaping; aiogram-i18n's `QUOTE` accepts these decoration names (Telegram's Markdown decoration escapes the MarkdownV2 reserved characters too). Every interpolation in markup needs the appropriate quoting function: unquoted values are treated as template markup and can alter the parsed structure. `QUOTE` is for text content; URL attributes or code need context-appropriate escaping.

Fluent Compile and Runtime both return ordinary completed strings, which TextCompose parses. Jinja2Core's HTML autoescape protects `{{ name }}` in HTML templates; do not also apply its `quote` filter to the same value, or it will be escaped twice. GNU gettext has no built-in `QUOTE`; its source template is formatted by TextCompose while preserving interpolation boundaries. Other backends can expose `get_markup_parts` when they need TextCompose to keep values separate until the markup parser identifies text, URL, and code contexts.

For a backend that selects a Python format string, `TemplateMarkupTranslator` provides an adapter:

```python
from textcompose.ext import TemplateMarkupTranslator

def lookup(key, locale, **params):
    return "<b>{name}</b>" if params["role"] == "admin" else "{name}"

translator = TemplateMarkupTranslator(lookup)
view = n.TelegramHTML(n.Tr("greeting", name=tc.D.name, role=tc.D.role))
message = tc.render(view, {"name": "<Ada>", "role": "admin"}, target=t.TelegramHTML, i18n=translator)
# <b>&lt;Ada&gt;</b>
```

An opaque translator providing only `get()` may return a complete markup string, including rendered parameters. TextCompose parses the string it receives; it cannot infer which substrings came from parameters. Such a backend must escape values in its own template system before returning the string. Custom markup formats implement `MarkupFormat.parse_interpolated` to interpret a string and any separately preserved values in their own syntax.

## 🧩 Extend TextCompose

Import public contracts from `textcompose.ext` and register target handlers with `@renders`:

```python
from textcompose.ext import Inline, Node, renders
from textcompose.targets import Plain

class Badge(Node[Inline]):
    def __init__(self, label: str) -> None:
        super().__init__()
        self.label = label

    @renders(Plain)
    def render_plain(self) -> str:
        return f"[{self.label}]"
```

Custom computed nodes can implement `Node.compile`; use `Compiler.map` to bind expressions and format output. See [textcompose.ext](src/textcompose/ext.py) for the public extension types.

## 🛠 Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, checks, and project layout.

## 📄 License

[Apache-2.0](LICENSE)
