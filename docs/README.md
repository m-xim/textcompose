# TextCompose documentation

[Run the greeting](../README.md#try-it) or [install TextCompose in your project](../README.md#install). To learn the basics step by step, [build a task digest](getting-started.md).

## Examples by task

| Goal | Start here |
| --- | --- |
| Build a message from data | [Add a fallback](getting-started.md#2-handle-an-empty-list), [filter a list](python-syntax.md#filter-an-iterable), [cap a loop](components.md#limit-a-loop-and-show-the-remaining-count) |
| Send to Telegram | [Render HTML](getting-started.md#3-render-the-digest-for-telegram), [send a Rich Message with aiogram](targets-and-integrations.md#aiogram-rich-messages), [add a copy button](options-and-policies.md#node-options-opts-and-) |
| Publish Markdown | [Render a GitHub table](targets-and-integrations.md#render-a-github-checklist) |
| Reuse existing content | [Load a Jinja template](targets-and-integrations.md#jinja2), [translate a message](targets-and-integrations.md#translations-ntr), [parse existing markup](targets-and-integrations.md#markup-parsing-telegramhtml-telegrammarkdownv2-md) |
| Control output size | [Fit a character budget](options-and-policies.md#fit-a-message-into-a-character-budget) |

## Guides by topic

- [Nodes and runtime filters](components.md) for composing messages and reading render data
- [Tree](tree.md) for nested text trees, layout, and connector styles
- [Python syntax](python-syntax.md) for expressions, collections, and composition operators
- [Targets](targets.md) for accepted target values, output types, and formatting support
- [Options and limits](options-and-policies.md) for target options and validation policies
- [Templates and integrations](targets-and-integrations.md#templates-and-markup-parsing) for translations, markup, optional extras, and framework adapters
- [Rendering and extensions](runtime-and-extensions.md) for `render`, `compile`, custom nodes, targets, and parsers

[Contributing](../CONTRIBUTING.md)
