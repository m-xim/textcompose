# Build a task digest

Start with the [runnable greeting](../README.md#try-it). Keep its imports in `example.py` and use the same command after each change.

## 1. Add a task list

Replace everything below the imports with this code:

```python
view = n.Doc(
    n.Paragraph("Hello, ", n.Bold(tc.D.name), "!"),
    n.For(tc.D.tasks, mode="list")[n.Paragraph(tc.L.item)],
)

data = {"name": "Ada & Sam", "tasks": ["Review", "Ship"]}
print(tc.render(view, data))
```

```text
Hello, Ada & Sam!

• Review
• Ship
```

`tc.L.item` reads the current task. See [loop modes and limits](components.md#limit-a-loop-and-show-the-remaining-count).

## 2. Handle an empty list

Replace the `n.For(...)` line with this conditional block:

```python
    n.If(
        tc.D.tasks,
        n.For(tc.D.tasks, mode="list")[n.Paragraph(tc.L.item)],
        n.Paragraph("All caught up!"),
    ),
```

Set `data["tasks"] = []` before the print call.

```text
Hello, Ada & Sam!

All caught up!
```

## 3. Render the digest for Telegram

Remove the line that empties the task list and replace the print call:

```python
print(tc.render(view, data, target=t.TelegramHTML))
```

```html
Hello, <b>Ada &amp; Sam</b>!

• Review
• Ship
```

See [output targets](targets.md#output-targets) for the corresponding Telegram parse mode and supported formats.

## 4. Reuse the digest

Replace the print call:

```python
renderer = tc.compile(view, target=t.TelegramHTML)
print(renderer(data))
print(renderer({"name": "Grace", "tasks": []}))
```

The second digest is:

```html
Hello, <b>Grace</b>!

All caught up!
```

See [when to compile and cache a view](runtime-and-extensions.md#renderer-cache).

[Find your next task in the documentation](README.md).
