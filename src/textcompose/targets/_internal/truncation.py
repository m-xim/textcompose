"""Safe fallback for a serialized text format with a size limit.

When a serialized document is too long, emit escaped plain text rather than
cutting through an entity, delimiter, or tag. The limit counts output characters.
"""

from collections.abc import Callable
from copy import deepcopy

from lxml import html


def html_text(markup: str) -> str:
    return html.fragment_fromstring(markup, create_parent="div").text_content()


def truncate_html(markup: str, max_chars: int, escape: Callable[[str], str]) -> str:
    """Keep whole HTML elements where the serialized budget permits it."""
    from textcompose.targets.html import serialize

    root = html.fragment_fromstring(markup, create_parent="tc-fragment")
    visible = root.text_content()

    def candidate(count: int) -> str:
        tree = deepcopy(root)
        remaining = count
        last = None

        def walk(node):
            nonlocal remaining, last
            if node.text:
                node.text = node.text[:remaining]
                remaining -= len(node.text)
                if node.text:
                    last = (node, "text")
            for child in list(node):
                tail = child.tail
                child.tail = None
                if remaining:
                    walk(child)
                else:
                    node.remove(child)
                if tail and remaining:
                    tail = tail[:remaining]
                    remaining -= len(tail)
                    # Preserve the tail even if the child has no text itself.
                    child.tail = tail
                    if tail:
                        last = (child, "tail")

        walk(tree)
        if last is None:
            return ""
        node, field = last
        setattr(node, field, getattr(node, field) + "…")
        return serialize(tree)

    low, high = 1, len(visible)
    best = ""
    while low <= high:
        middle = (low + high) // 2
        value = candidate(middle)
        if value and len(value) <= max_chars:
            best = value
            low = middle + 1
        else:
            high = middle - 1
    return best or truncate_escaped(visible, max_chars, escape)


def markdown_text(markup: str, *, telegram: bool = False) -> str:
    if telegram:
        # Reuse the same Telegram inline parser as the public markup node.
        from textcompose.core.compiler import Compiler
        from textcompose.core.runtime.frame import EMPTY_FRAME
        from textcompose.nodes.inline._internal.parsing import parse_telegram_markdown_v2
        from textcompose.targets.plain import Plain

        return Compiler(Plain()).compile_root(parse_telegram_markdown_v2(markup))(EMPTY_FRAME)

    from markdown_it import MarkdownIt

    return html_text(MarkdownIt("commonmark").enable("table").render(markup)).rstrip("\n")


def truncate_escaped(text: str, max_chars: int, escape: Callable[[str], str]) -> str:
    """Escape complete characters and reserve space for the truncation marker."""
    if max_chars <= 1:
        return "…" if max_chars else ""
    parts: list[str] = []
    remaining = max_chars - 1
    for char in text:
        escaped = escape(char)
        if len(escaped) > remaining:
            break
        parts.append(escaped)
        remaining -= len(escaped)
    return "".join(parts) + "…"
