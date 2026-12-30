"""GFM HTML construction using lxml's mixed-content builder."""

from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any

from lxml import html
from lxml.html.builder import E

from textcompose.targets.html import clean_text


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
