# Target reference

A target controls the return type, escaping, and how each node is represented. See [the README example](../README.md#try-it) to render one view for two destinations.

## Output targets

Pass a target class, configured instance, or supported string alias to `tc.render` or `tc.compile`. Omit `target=` to use `Plain`. Call `tc.resolve_target(...)` when you need the resolved instance. The built-in aliases are case-insensitive and allow surrounding whitespace.

| Target | Import module | String alias | Output | `parse_mode` |
| --- | --- | --- | --- | --- |
| `Plain` | `textcompose.targets` | `"plain"` | `str` | `None` |
| `TelegramEntities` | `textcompose.targets` | `"entities"`, `"telegram_entities"` | `TelegramTextMessageDict` | `None` |
| `TelegramHTML` | `textcompose.targets` | `"html"`, `"telegram_html"` | `str` | `"HTML"` |
| `TelegramMarkdownV2` | `textcompose.targets` | `"telegram_markdown_v2"` | `str` | `"MarkdownV2"` |
| `GitHubFlavoredMarkdown` | `textcompose.targets` | `"gfm"`, `"github_flavored_markdown"` | `str` | `None` |
| `TelegramRich` | `textcompose.targets.telegram_rich` | — | `InputRichMessageDict` | `None` |

For Telegram strings, pass `renderer.parse_mode` with the rendered text, without escaping it again. For `TelegramEntities`, pass `text` and `entities` directly (or via [`to_aiogram_entities`](targets-and-integrations.md#aiogram-messages-and-entities)) with `parse_mode=None`. None of the built-in targets require optional dependencies.

### Configure a target

All targets accept [`policy=`](options-and-policies.md#policies-and-limits-tcpolicy). String targets accept `block_sep="\n\n"` to control the separator used when joining blocks. `TelegramHTML` accepts `escape=True`; keep it enabled for dynamic text. `GitHubFlavoredMarkdown(hard_breaks=True)` emits Markdown hard breaks for newlines in inline text. [Telegram Rich](#telegram-rich-messages) accepts message-level metadata.

```python
import textcompose as tc
from textcompose import nodes as n, targets as t

view = n.Doc(n.Paragraph("Build passed"), n.Paragraph("Ready to deploy"))
print(tc.render(view, target=t.Plain(block_sep="\n")))
```

```text
Build passed
Ready to deploy
```

`Target` and `TextFormat` are base classes exported from `textcompose.targets`. To implement custom rendering, see [the extension API](runtime-and-extensions.md#custom-targets).

## Target support matrix

See [limits](options-and-policies.md#policies-and-limits-tcpolicy) for budget behavior.

| Feature | Plain | Telegram Entities | Telegram HTML | Telegram MarkdownV2 | GFM | Telegram Rich |
| --- | --- | --- | --- | --- | --- | --- |
| `Bold`, `Italic`, `Strike`, `Code` | Text | Entities | Tags | MarkdownV2 | Markdown | Rich text |
| `Underline`, `Spoiler`, `Mark`, `Sub`, `Sup` | Text | Underline and spoiler entities, mark as bold, sub/sup as text | Underline and spoiler tags, mark as bold, sub/sup as text | Underline and spoiler syntax, mark as bold, sub/sup as text | Underline and sub/sup HTML, spoiler and mark as text | Rich text |
| `Link`, `Mention`, `Emoji`, `Time` | Link adds URL, others use display text or fallback | `text_link`, `custom_emoji`, `date_time` entities | Links, custom-emoji and time tags | Links, custom-emoji and time syntax | Links, mention/emoji/time display text | Rich text |
| `Anchor`, `Ref` | Label only | Label only | Label only | Label only | HTML anchor and Markdown link | Anchor, anchor link, reference definition or link |
| Explicit `Text` entities | Raises `ComposeError` | Entities (when text matches value) | Raises `ComposeError` | Raises `ComposeError` | Raises `ComposeError` | Rich text |
| `Math` | LaTeX source | `code` or `pre` entity | Code or preformatted source | Inline or fenced code | Inline or display math | Inline or display math |
| `Heading`, `Section` | Text; level ignored | Bold; closed section becomes expandable quote | Bold; closed section becomes expandable quote | Bold; closed section becomes expandable quote | Headings; explicit `open=` creates details | Heading blocks; explicit `open=` creates details |
| `List`, `Item` | Text markers and checkboxes | Text markers and checkboxes | Text markers and checkboxes | Escaped text markers and checkboxes | Markdown lists with numeric start and checkboxes | List items with style, numbering, and checkboxes |
| `Quote`, `PullQuote` | Text quote markers and credit | Blockquote, expandable on `Quote` | Blockquote, expandable on `Quote` | Blockquote, expandable on `Quote` | Markdown blockquote and credit | Blockquote, expandable blockquote, pull quote and credit |
| `CodeBlock` | Raw code | `pre` entity, optional language | Preformatted, optional language | Fenced code, optional language | Fenced code, optional language | Preformatted block, optional language |
| `Table` | Pipe table | Pipe table inside `pre` entity | Pipe table inside `<pre>` | Pipe table inside fenced code | GFM table | Table with cell metadata and presentation options |
| `Media`, `Gallery` | Source labels and captions | Media links and captions | Media links and captions | Media links and captions | Images for photo/animation, links for other media | Media blocks, collage or slideshow |
| `Map` | Coordinates and caption | Google Maps link | Google Maps link | Google Maps link | Google Maps link | Map block |
| `Button`, `Buttons` | Label or link fallback | Label or link fallback | Label or link fallback | Label or link fallback | Label or link fallback | Inline button or button rows |
| `Thinking` with `draft=True` | Text | Text | Text | Text | Paragraph | Thinking block |
| `Native` | — | `Span` | `Span`, `RawHTML` | `Span` | — | `RichBlock`, `RichText` |

## Telegram text + entities (`TelegramEntities`)

`TelegramEntities` renders `{"text": str, "entities": list[MessageEntityDict]}` with UTF-16 `offset` and `length` values ready for Telegram Bot API methods (`sendMessage`, `editMessageText`, media captions) without `parse_mode` or escaping overhead:

```python
import textcompose as tc
from textcompose import nodes as n, targets as t

view = n.Paragraph("Hello, ", n.Bold(tc.D.name), "!")
print(tc.render(view, {"name": "Ada 🚀"}, target=t.TelegramEntities))
```

```text
{'text': 'Hello, Ada 🚀!', 'entities': [{'type': 'bold', 'offset': 7, 'length': 6}]}
```

`TelegramEntities`, `TelegramHTML`, and `TelegramMarkdownV2` share the same `TelegramTarget` tree. Pass [`policy=t.TELEGRAM_POLICY`](options-and-policies.md#built-in-telegram-policies) (or `t.TELEGRAM_CAPTION_POLICY`) to enable Telegram Bot API nesting validation and 4096/1024 UTF-16 budgets.

## Telegram Rich messages

Use `TelegramRich` to generate a structured payload with `blocks`. Pass `is_rtl=` and `skip_entity_detection=` on the target to include those flags in the result. Unspecified flags are omitted.

```python
import textcompose as tc
from textcompose import nodes as n
from textcompose.targets.telegram_rich import TelegramRich

view = n.Doc(n.Thinking("Preparing report…"), n.Paragraph("Ready"))
target = TelegramRich(skip_entity_detection=True)
print(tc.render(view, target=target, draft=True))
print(tc.render(view, target=target))
```

```text
{'blocks': [{'type': 'thinking', 'text': 'Preparing report…'}, {'type': 'paragraph', 'text': 'Ready'}], 'skip_entity_detection': True}
{'blocks': [{'type': 'paragraph', 'text': 'Ready'}], 'skip_entity_detection': True}
```

- A `Footer` after regular content gets an automatic divider. Inside a quote, a divider renders as text.
- A Python `datetime` used as content becomes a date-time object. Use `Time` to specify visible text or a format.
- `Media(kind="auto")` uses the source extension, ignoring query and fragment suffixes. Telegram Rich detects `.ogg` and `.opus` as voice notes. An explicit kind takes precedence.
- `Buttons` creates rows of up to eight buttons. Use `per_row=` to make shorter rows. Use `Button` inside a paragraph for an inline action. See [button options](options-and-policies.md#built-in-telegramrich-option-factories).
- See [the Rich policy presets](options-and-policies.md#built-in-telegram-rich-policies) to opt into message and caption budgets (`TelegramRich(policy=TELEGRAM_RICH_POLICY)`) and [aiogram](targets-and-integrations.md#aiogram-messages-and-entities) for converting the payload for transport.

### Native payloads

Use `Native` when you already know the Telegram Rich object fields. The target accepts `RichBlock` for blocks and `RichText` for inline objects. `Native` defaults to block kind; use `Native[Inline]` for inline content. Native fields can read render data and embed nodes. Choose the [shared nodes](components.md#block-nodes) when a view needs other targets.

```python
import textcompose as tc
from textcompose import nodes as n
from textcompose.targets.telegram_rich import RichBlock, TelegramRich

view = n.Native(RichBlock, type="paragraph", text=tc.D.status)
print(tc.render(view, {"status": "Ready"}, target=TelegramRich))
```

```text
{'blocks': [{'type': 'paragraph', 'text': 'Ready'}]}
```

`InputRichMessageDict`, `InputRichBlockUnion`, and `RichTextUnion` are exported type annotations for the output and its parts.
