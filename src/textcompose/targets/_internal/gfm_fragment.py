"""GFM HTML construction and DOM budget helpers using lxml's mixed-content builder."""

import re
from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any

from lxml import html
from lxml.html.builder import E

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def clean_text(value: str) -> str:
    return _CONTROL_CHARS_RE.sub("", value)


def serialize(node: html.HtmlElement) -> str:
    result = html.tostring(node, encoding="unicode", with_tail=False)
    return result[13:-14] if node.tag == "tc-fragment" else result


def join(parts: Sequence[Any], sep: Any = None) -> html.HtmlElement:
    children = []
    for index, part in enumerate(parts):
        if index and sep is not None:
            children.append(deepcopy(sep))
        if part is not None:
            children.append(
                html.fragment_fromstring(part, create_parent="tc-fragment")
                if isinstance(part, str) and part
                else deepcopy(part)
            )
    result = E("tc-fragment", *children)
    for wrapper in list(result.iterdescendants("tc-fragment")):
        wrapper.drop_tag()
    return result


def text(value: str, *, hard_breaks: bool = False) -> html.HtmlElement:
    parts = clean_text(value).split("\n") if hard_breaks else [clean_text(value)]
    return E(
        "tc-fragment", *[item for index, part in enumerate(parts) for item in ((E.br(), part) if index else (part,))]
    )


def element(tag: str, content: Any = None, *, attrs: Mapping[str, str] | None = None) -> html.HtmlElement:
    if isinstance(content, str) and content:
        content = html.fragment_fromstring(content, create_parent="tc-fragment")
    node = join([content])
    node.tag = tag
    node.attrib.update(attrs or {})
    return node


def text_content(value: html.HtmlElement) -> str:
    node = deepcopy(value)
    for br in node.iter("br"):
        br.tail = "\n" + (br.tail or "")
    return node.text_content()


def count_dom_chars(value: Any) -> int:
    """Count visible characters in a GFM intermediate DOM node."""
    if value is None or value == "":
        return 0
    if isinstance(value, str):
        return len(value)
    if not isinstance(value, html.HtmlElement):
        return len(str(value))

    def count_el(el: html.HtmlElement) -> int:
        if el.tag == "br":
            return 1
        if el.tag == "tc-math":
            return len(el.get("data-latex", ""))
        if el.tag == "img":
            return len(el.get("alt", ""))
        if el.tag in ("tc-anchor", "hr", "input"):
            return 0
        total = len(el.text) if el.text else 0
        for child in el:
            if isinstance(child.tag, str):
                total += count_el(child)
            if child.tail:
                total += len(child.tail)
        return total

    return count_el(value)


def truncate_dom(value: Any, max_chars: int) -> html.HtmlElement | str:
    """Truncate a GFM DOM tree to at most `max_chars` visible characters while keeping tags intact."""
    if max_chars <= 0 or value is None or value == "":
        return ""
    if count_dom_chars(value) <= max_chars:
        return value
    if max_chars == 1:
        return text("…")
    root = deepcopy(value) if isinstance(value, html.HtmlElement) else join([str(value)])
    remaining = max_chars - 1
    ellipsis_embedded = False
    last: tuple[html.HtmlElement, str] | None = None

    def append_text(
        parent: html.HtmlElement, prev: html.HtmlElement | None, chunk: str
    ) -> tuple[html.HtmlElement, str]:
        if prev is None:
            parent.text = (parent.text or "") + chunk
            return (parent, "text")
        prev.tail = (prev.tail or "") + chunk
        return (prev, "tail")

    def walk(el: html.HtmlElement) -> bool:
        nonlocal remaining, ellipsis_embedded, last
        if el.tag in ("tc-anchor", "hr", "input"):
            return True
        if el.tag == "br":
            if remaining <= 0:
                return False
            remaining -= 1
            last = (el, "tail")
            return True
        if el.tag == "tc-math":
            expr = el.get("data-latex", "")
            if not expr:
                return False
            if len(expr) > remaining:
                el.set("data-latex", expr[:remaining] + "…")
                remaining = 0
                ellipsis_embedded = True
                last = (el, "tail")
                return True
            remaining -= len(expr)
            last = (el, "tail")
            return True
        if el.tag == "img":
            alt = el.get("alt", "")
            if len(alt) > remaining:
                remaining = 0
                return False
            remaining -= len(alt)
            last = (el, "tail")
            return True

        kept = False
        if el.text:
            orig = el.text
            cut = orig[:remaining]
            el.text = cut or None
            remaining -= len(cut)
            if len(cut) < len(orig):
                remaining = 0
            if cut:
                last = (el, "text")
                kept = True

        prev: html.HtmlElement | None = None
        for child in list(el):
            tail = child.tail
            child.tail = None
            if isinstance(child.tag, str) and remaining > 0 and walk(child):
                prev = child
                kept = True
            else:
                el.remove(child)
            if tail and remaining > 0:
                cut = tail[:remaining]
                remaining -= len(cut)
                if len(cut) < len(tail):
                    remaining = 0
                if cut:
                    last = append_text(el, prev, cut)
                    kept = True
        return kept

    walk(root)
    if last is None:
        return text("…")
    if not ellipsis_embedded:
        target_el, field = last
        setattr(target_el, field, (getattr(target_el, field) or "") + "…")
    return root
