# TextCompose

[![PyPI version](https://img.shields.io/pypi/v/textcompose?color=blue)](https://pypi.org/project/textcompose)
[![License](https://img.shields.io/github/license/m-xim/textcompose.svg)](LICENSE)
[![Tests](https://github.com/m-xim/textcompose/actions/workflows/ci.yml/badge.svg)](https://github.com/m-xim/textcompose/actions/workflows/ci.yml)
[![Release](https://github.com/m-xim/textcompose/actions/workflows/release.yml/badge.svg)](https://github.com/m-xim/textcompose/actions/workflows/release.yml)
[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/m-xim/textcompose)

TextCompose builds reusable messages and documents in Python. Compose text, headings, and lists with your data, then render the same view as plain text, Telegram HTML, or GitHub Flavored Markdown. Each target handles its own formatting and escaping.

> The examples use the v2 alpha from GitHub. The PyPI badge tracks the published version.

<a name="try-it"></a>

## ⚡ Try it

Requires Python 3.14 or newer. Save this as `example.py`:

```python
import textcompose as tc
from textcompose import nodes as n, targets as t

view = n.Paragraph("Hello, ", n.Bold(tc.D.name), "!")
data = {"name": "Ada & Sam"}

print(tc.render(view, data))
print(tc.render(view, data, target=t.TelegramHTML))
```

Run it with uv from any directory containing `example.py`:

```bash
uv run --no-project --python 3.14 --with "textcompose @ git+https://github.com/m-xim/textcompose@v2" python example.py
```

```text
Hello, Ada & Sam!
Hello, <b>Ada &amp; Sam</b>!
```

<a name="install"></a>

## 📦 Install

In an activated Python 3.14+ environment:

```bash
python -m pip install "textcompose @ git+https://github.com/m-xim/textcompose@v2"
```

For an existing uv project:

```bash
uv add "textcompose @ git+https://github.com/m-xim/textcompose@v2"
```

Run the saved example with `python example.py` or `uv run python example.py` in a uv project.

<a name="learn-more"></a>

## 📚 Learn more

- [Build a task digest from this greeting](docs/getting-started.md)
- [Find an example for your task](docs/README.md#examples-by-task)
- [Contribute to TextCompose](CONTRIBUTING.md)

<a name="license"></a>

## 📄 License

[Apache-2.0](LICENSE)
