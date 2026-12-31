# Options and Policies

## Node options (`opts=` and `@`)

```python
import textcompose as tc
from textcompose import nodes as n
from textcompose.targets.telegram_rich import TelegramRich

button = n.Button("Copy") @ TelegramRich.button(copy_text="PROMO2026")
message = tc.render(n.Buttons(button), target=TelegramRich)
print(message["blocks"][0]["buttons"][0]["copy_text"]["text"])
```

```text
PROMO2026
```

When a node constructor exposes `opts=`, pass options at construction or attach them to a clone with `@`. Pass multiple options as a tuple or list, or chain `@`. See [Telegram Rich factories](#built-in-telegramrich-option-factories) for supported settings.

Options are matched by `Option` type and target class MRO at compile time:
- Options scoped to an unrelated target are ignored and their `Lazy` expressions are never compiled or evaluated.
- Subclass targets inherit options scoped to their parent target.
- `repr(node)` prints attached options with their target prefix.

### Built-in `TelegramRich` option factories

- **Media.** Attach to `Media`. Credit is a caption field. Spoilers apply to photos, videos, and animations. Width and height apply to videos and animations. Media option values can read render data.
- **Buttons.** Attach to `Button`. Select exactly one action via `url=`, one of the action fields, or `disabled=True`. The presentation field `style="link"` requires `callback_data`. Use plain text, custom emoji, or date-time in the label. For `web_app` and `login_url`, pass dictionaries with a `url`. For `switch_inline_query_chosen_chat`, pass a dictionary with optional `query` and `allow_user_chats`, `allow_bot_chats`, `allow_group_chats`, or `allow_channel_chats` flags.
- **Tables.** Attach to `Table` to set the compact, striped, and bordered flags on the Rich table block. Cell alignment and spans are set on [`Cell`](components.md#block-nodes).
- **Entities.** Attach to `Text` to set an explicit entity kind (`EntityKind.HASHTAG`, `CASHTAG`, `BOT_COMMAND`, `MENTION`, `URL`, `EMAIL`, `PHONE`, `BANK_CARD`, or `TON_ADDRESS` from `textcompose.nodes.EntityKind`). `TelegramRich` accepts an independent string `value`; `TelegramEntities` accepts `TelegramEntities.entity(kind=..., value=...)` when the visible text matches the entity value. String targets (`Plain`, `TelegramHTML`, `TelegramMarkdownV2`, `GitHubFlavoredMarkdown`) raise `ComposeError` for explicit entities.
- **References.** Attach to `Ref` and set `kind="anchor"` for a link to a named `Anchor`, `"definition"` for a named reference, or `"reference"` for a link to one.

`MediaOpts`, `TableOpts`, and `ButtonOpts` are also available directly from `textcompose.targets.telegram_rich`. See [target support](targets.md#target-support-matrix) for fallbacks.

## Writing custom options

Subclass `Option[TargetNode]` from `textcompose.ext` as a frozen dataclass and optionally bind it to a target with `target=`:

```python
from dataclasses import dataclass
from textcompose.ext import Option
from textcompose.nodes import Paragraph
from textcompose.targets import Plain

@dataclass(frozen=True, slots=True)
class HighlightOpts(Option[Paragraph], target=Plain):
    color: str = "yellow"
```

Read attached options inside a target renderer via `Compiler.find_option(node, HighlightOpts, target=type(self))`. Register an option resolver with `@resolves` when the option needs to bind dynamic values. See [the extension API](runtime-and-extensions.md#register-value-formatters-and-resolvers).

## Policies and limits (`tc.Policy`)

`Policy` is a frozen dataclass that controls nesting validation and output budgets. All built-in targets use `DEFAULT_POLICY` (validation and truncation disabled) by default; pass `policy=` to a target constructor or override it per call with `tc.compile(..., policy=...)` or `tc.render(..., policy=...)`. Use `dataclasses.replace` to change individual fields of an existing policy preset.

### Fit a message into a character budget

```python
import textcompose as tc
from textcompose import nodes as n

view = n.Paragraph(tc.D.title)
policy = tc.Policy(max_chars=6, limit_mode="truncate")
print(tc.render(view, {"title": "Weekly report"}, policy=policy))
```

```text
Weekl…
```

### What happens when a rule is exceeded

- **Nesting:** `strict` raises `NestingError` at compilation. `coerce` uses a matching entry in `coerce_rules` or unwraps the offending node's content. `ignore` bypasses nesting checks. A custom coercion callback receives `(node, compiler, frame)`, plus a dictionary of evaluated required slots for nodes with such slots.
- **Length:** Limits are evaluated on the target's intermediate structure before final serialization, so `truncate` mode preserves balanced tags, spans, and entities without re-parsing output strings. For `TelegramEntities`, `TelegramHTML`, and `TelegramMarkdownV2`, `max_chars` counts visible text in UTF-16 code units (matching Telegram Bot API). For `Plain`, `GitHubFlavoredMarkdown`, and `TelegramRich`, `max_chars` counts visible Unicode characters (`TelegramRich` also counts `max_blocks` recursively across containers and list items).
- **Budget scope:** `max_chars=0` means unlimited. Use `max_blocks` with Telegram Rich. String targets reject a block budget unless limit checks are disabled.
- **Extra checks:** Custom limits receive the output after truncation. See [rendering errors](runtime-and-extensions.md#errors) for diagnosing failures.

See the [policy source](../src/textcompose/core/policy.py) for fields and defaults.

### Built-in Telegram policies

Import these presets from `textcompose.targets` (or `textcompose.targets.telegram`):

- `TELEGRAM_POLICY` (opt-in preset for `TelegramEntities`, `TelegramHTML`, and `TelegramMarkdownV2`): `nesting_mode="strict"`, `limit_mode="truncate"`, `max_chars=4096` (UTF-16 visible code units per Telegram Bot API `sendMessage`), and `disallowed_inside=TELEGRAM_DISALLOWED_INSIDE`.
- `TELEGRAM_CAPTION_POLICY`: copy of `TELEGRAM_POLICY` with `max_chars=1024` (UTF-16 visible code units per Telegram Bot API media captions).

`TELEGRAM_DISALLOWED_INSIDE` prevents:
- Inside `Code`: inline formatting and entities (`Bold`, `Italic`, `Underline`, `Strike`, `Spoiler`, `Mark`, `Sub`, `Sup`, `Link`, `Mention`, `Ref`, `Emoji`, `Time`, `Code`, `Math`).
- Inside `Quote` / `PullQuote`: nested `Quote` and `PullQuote`.

Use `count_telegram_entities_chars(message)`, `count_telegram_html_chars(markup)`, or `count_telegram_tree_chars(node)` to measure visible UTF-16 code units.

### Built-in Telegram Rich policies

Import these presets from `textcompose.targets.telegram_rich`:

- `TELEGRAM_RICH_POLICY`: `nesting_mode="strict"`, `limit_mode="truncate"`, `max_blocks=500`, `max_chars=32_000`, and `disallowed_inside=TELEGRAM_RICH_DISALLOWED_INSIDE`.
- `TELEGRAM_RICH_CAPTION_POLICY`: copy of `TELEGRAM_RICH_POLICY` with `max_chars=1024`.

`TELEGRAM_RICH_DISALLOWED_INSIDE` prevents:
- Inside `Code`: `Bold`, `Italic`, `Underline`, `Strike`, `Spoiler`, `Mark`, `Sub`, `Sup`, `Link`, `Mention`, `Ref`.
- Inside `Heading`: `Quote`, `Table`, `List`, `CodeBlock`, `Media`, `Gallery`, `Map`, `Buttons`.
- Inside `PullQuote`: `Quote`, `Table`, `List`, `CodeBlock`.

To raise `LimitError` instead of truncating, use `replace(TELEGRAM_RICH_POLICY, limit_mode="strict")`. To truncate within a smaller budget while keeping the other preset rules, use `replace(TELEGRAM_RICH_POLICY, max_chars=4096)`.

Use `count_rich_message_chars(message)` to measure a Rich payload and `make_max_length_limit(max_length, name="max_length")` to create a callback for `Policy.limits`. Both are exported from `textcompose.targets.telegram_rich`.
