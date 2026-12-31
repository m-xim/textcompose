# Targets, Templates, and Integrations

See [output targets](targets.md#output-targets) for format selection and the [support matrix](targets.md#target-support-matrix) for feature fallbacks.

## Render a GitHub checklist

```python
import textcompose as tc
from textcompose import nodes as n, targets as t

checklist = n.Doc(
    n.H1("Release checklist"),
    n.Table(
        ("Notifications", "Ready"),
        ("Reports", "In review"),
        headers=("Feature", "Status"),
    ),
)
print(tc.render(checklist, target=t.GitHubFlavoredMarkdown))
```

```markdown
# Release checklist

| Feature       | Status    |
| ------------- | --------- |
| Notifications | Ready     |
| Reports       | In review |
```

See [GitHub Flavored Markdown](targets.md#output-targets) for the target configuration.

## Templates and markup parsing

### Python format strings

```python
import textcompose as tc
from textcompose import nodes as n

view = n.Format("Hello, {name}! You have {count} alerts.")
print(tc.render(view, {"name": "Ada", "count": 2}))
```

```text
Hello, Ada! You have 2 alerts.
```

`Format` uses Python’s `str.format_map` with the render data.

### Jinja2

Install the [`jinja` extra](#install-optional-integrations). For inline template text, use `Jinja`.

```python
import textcompose as tc
from jinja2 import DictLoader, Environment
from textcompose.integrations.jinja import JinjaTemplate

env = Environment(loader=DictLoader({"welcome.txt": "Welcome, {{ name }}!"}))
view = JinjaTemplate("welcome.txt")
print(tc.render(view, {"name": "Ada"}, jinja_env=env))
```

```text
Welcome, Ada!
```

#### Jinja context and escaping

| Setting | Behavior |
| --- | --- |
| Render data | A mapping whose keys are available as template variables. `env` and `loop` expose [render context](components.md#runtime-filters-tcc-tcd-tcl). |
| `jinja_env=` | A synchronous Jinja environment with your filters, globals, and loaders. Named templates require a loader. Configure the environment before rendering. |
| Direct rendering | Template output is treated as literal text and escaped by the target. Inline node values render as plain text. |
| Markup source | Wrap `Jinja` or `JinjaTemplate` in [`n.TelegramHTML(...)`, `n.TelegramMarkdownV2(...)`, or `n.Md(...)`](#markup-parsing-telegramhtml-telegrammarkdownv2-md) to parse template markup across any target while keeping variable substitutions literal (inline `Node` values are rejected in markup-source mode). |

Each compiled Jinja node caches overlays per supplied environment. The overlay leaves the supplied environment intact and uses its own compilation settings without its bytecode cache.

### Translations (`n.Tr`)

```python
import textcompose as tc
from textcompose import nodes as n

def translate(key, **params):
    return {"greeting": "Welcome, {name}!"}[key].format(**params)

view = n.Tr("greeting", name=tc.D.name)
print(tc.render(view, {"name": "Ada"}, translator=translate))
```

```text
Welcome, Ada!
```

Pass a callable or an object with `.get(key, **params)` via `translator=` or `i18n=`. When `locale=` resolves to a value other than `None`, it becomes the second positional argument. A resolved parameter of `None` or an empty string from a non-node value suppresses the translation. Inline node parameters are rendered for the current target before lookup. For translations containing formatting, see [markup parsing](#markup-parsing-telegramhtml-telegrammarkdownv2-md).

### Markup parsing (`TelegramHTML`, `TelegramMarkdownV2`, `Md`)

```python
import textcompose as tc
from textcompose import nodes as n, targets as t

view = n.TelegramHTML(n.Format("<b>{name}</b>"))
print(tc.render(view, {"name": "<Ada>"}, target=t.TelegramHTML))
```

```html
<b>&lt;Ada&gt;</b>
```

The input parser and output target are separate choices. Use `n.Md`, `n.TelegramHTML`, or `n.TelegramMarkdownV2` to read inline markup, then select the destination with `target=`. See [custom markup formats](runtime-and-extensions.md#custom-markup-formats) for `textcompose.ext.Markup`.

A source can be a string, a lazy string or iterable of markup parts, `Format`, `Tr`, or `Jinja` / `JinjaTemplate`. Markup parts are strings for markup and `(text, False)` for literal dynamic values. Pass Telegram output directly with the [matching parse mode](targets.md#output-targets).

#### aiogram-i18n

Install the [`aiogram-i18n` extra](#install-optional-integrations). Inside an aiogram handler, wrap its `I18nContext` and render the translation:

```python
import textcompose as tc
from textcompose import nodes as n, targets as t
from textcompose.integrations.aiogram_i18n import AiogramI18n


def welcome(i18n, name):
    view = n.TelegramHTML(n.Tr("welcome", name=tc.D.name))
    return tc.render(view, {"name": name}, target=t.TelegramHTML, i18n=AiogramI18n(i18n))
```

With a gettext catalog, use Python format fields such as `Hello, <b>{name}</b>!`. The adapter keeps substituted values separate from the catalog markup. With Fluent cores, wrap interpolated text in the emitted markup with `QUOTE`:

```ftl
welcome = Hello, <b>{ QUOTE($name, parse_mode: "HTML") }</b>!
welcome-md = Hello, **{ QUOTE($name, parse_mode: "Markdown") }**!
```

Either HTML catalog example produces `Hello, <b>&lt;Ada&gt;</b>!` for the name `<Ada>`. Keep the original value in Fluent selectors and use `QUOTE` when emitting it. Fluent Compile and Runtime return completed strings. For aiogram-i18n’s Jinja2Core with HTML autoescape, use `{{ name }}` directly to avoid escaping the same value twice.

#### Custom translators with markup

Use `TemplateMarkupTranslator` from `textcompose.ext` for a service that returns Python format strings.

```python
import textcompose as tc
from textcompose import nodes as n, targets as t
from textcompose.ext import TemplateMarkupTranslator

def lookup(key, locale, **params):
    return "<b>{name}</b>" if params["role"] == "admin" else "{name}"

translator = TemplateMarkupTranslator(lookup)
view = n.TelegramHTML(n.Tr("greeting", name=tc.D.name, role=tc.D.role))
print(tc.render(view, {"name": "<Ada>", "role": "admin"}, target=t.TelegramHTML, i18n=translator))
```

```html
<b>&lt;Ada&gt;</b>
```

A custom backend can also implement `get_markup_parts(key, locale, **params)` and return markup and literal parts directly. Use one of these two interfaces to preserve the distinction between the template markup and substituted values. A plain callable or `.get()` used as a markup backend returns a string that is parsed as markup in full.

In HTML, use substitutions in text or attribute values. Interpolation in tag and attribute names raises an error. URL interpolation preserves supplied characters without percent-encoding. Build query strings with `urllib.parse.urlencode` before passing them in. `Tr` markup sources require plain render values for parameters.

## Install optional integrations

Use the [installation source from the README](../README.md#install) and add the extra to the package name. For example, in a uv project:

```bash
uv add "textcompose[jinja,aiogram] @ git+https://github.com/m-xim/textcompose@v2"
```

Available extras are `aiogram`, `aiogram-dialog`, `aiogram-i18n`, `jinja`, and `maxo`.

## Framework adapters

### aiogram messages and entities

Install the [`aiogram` extra](#install-optional-integrations).

```python
import textcompose as tc
from textcompose import nodes as n, targets as t
from textcompose.integrations.aiogram import to_aiogram_entities, to_aiogram_rich_message
from textcompose.targets.telegram_rich import TelegramRich

entities_payload = tc.render(n.Paragraph(n.Bold("Ready")), target=t.TelegramEntities)
send_kwargs = to_aiogram_entities(entities_payload, validate=True)
print(send_kwargs["text"], send_kwargs["entities"][0].type)

rich_payload = tc.render(n.Paragraph("Ready"), target=TelegramRich)
rich_message = to_aiogram_rich_message(rich_payload, validate=True)
print(rich_message.blocks[0].text)
```

```text
Ready bold
Ready
```

Unpack `**to_aiogram_entities(payload)` into `bot.send_message(...)` or `message.answer(...)` without setting `parse_mode`. Pass `to_aiogram_rich_message(payload)` as `rich_message=` to aiogram’s `SendRichMessage` or `SendRichMessageDraft`. In both helpers, `validate=False` (default) wraps dictionaries via `model_construct` without recursive Pydantic validation overhead; `validate=True` runs `model_validate`. For Rich multipart attachments, put the aiogram `InputFile` in the relevant media field of the payload before converting it. See [output targets](targets.md#output-targets) for dictionary outputs.

### Dialog widgets

The [`aiogram-dialog` and `maxo` extras](#install-optional-integrations) provide a `ComposeText` widget that renders with window data and requires a string target. If you pass an existing renderer, it supplies the target and policy. Set the window’s parse mode to match the renderer.

#### `aiogram-dialog`

```python
import textcompose as tc
from textcompose import nodes as n, targets as t
from textcompose.integrations.aiogram_dialog import ComposeText

renderer = tc.compile(n.Bold(tc.D.name), target=t.TelegramHTML)
widget = ComposeText(renderer)
print(renderer({"name": "Ada"}))
```

```html
<b>Ada</b>
```

The render environment exposes `i18n` and `translator` from window data, plus `dialog_manager`, `middleware_data`, and `jinja_env`. The adapter reads `jinja_env` from middleware data, with `DialogsJinjaEnvironment` from aiogram-dialog’s `setup_jinja` as the fallback key.

#### `maxo`

Use the same [widget interface](#dialog-widgets) with `from textcompose.integrations.maxo import ComposeText`. The render environment exposes `i18n` and `translator` from window data, plus `dialog_manager` and `maxo`. Use `tc.C.env.maxo.manager` to access the current manager.

To add a custom target, node, or parser, see [runtime and extension APIs](runtime-and-extensions.md).
