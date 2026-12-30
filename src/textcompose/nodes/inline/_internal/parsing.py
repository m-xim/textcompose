from functools import lru_cache
from typing import Any
from urllib.parse import parse_qs, urlsplit
from xml.etree.ElementTree import Element

import html5lib
from markdown_it import MarkdownIt
from markdown_it.rules_inline.state_inline import StateInline

from textcompose.core.node import Content, Inline, Node
from textcompose.nodes.inline.elements import (
    Bold,
    Code,
    Emoji,
    Italic,
    Link,
    Mark,
    Mention,
    Ref,
    ReferenceOptions,
    Spoiler,
    Strike,
    Sub,
    Sup,
    Text,
    Time,
    Underline,
)


def wrap_html_tag(tag: str, attrs: dict[str, str], children: list[Content[Inline]]) -> Content[Inline] | None:
    if not children:
        return None
    if (platform_node := parse_telegram_tag(tag, attrs, children)) is not None:
        return platform_node
    match tag:
        case "b" | "strong":
            return Bold(*children)
        case "i" | "em":
            return Italic(*children)
        case "u" | "ins":
            return Underline(*children)
        case "s" | "strike" | "del":
            return Strike(*children)
        case "mark":
            return Mark(*children)
        case "sub":
            return Sub(*children)
        case "sup":
            return Sup(*children)
        case "code":
            return Code(*children)
        case "a":
            href = attrs.get("href", "")
            return Link(*children, url=href) if href else Text(*children)
        case _:
            return Text(*children)


def parse_telegram_tag(tag: str, attrs: dict[str, str], children: list[Content[Inline]]) -> Content[Inline] | None:
    if tag in ("tg-spoiler", "spoiler") or (tag == "span" and attrs.get("class") == "tg-spoiler"):
        return Spoiler(*children)
    if tag == "a" and (href := attrs.get("href", "")).startswith("tg://user?id="):
        raw = href.removeprefix("tg://user?id=")
        return Mention(*children, identifier=int(raw) if raw.isdigit() else raw)
    if tag == "tg-emoji":
        identifier = attrs.get("emoji-id", "")
        return Emoji(Text(*children), identifier=identifier) if identifier else Text(*children)
    if tag == "tg-time":
        try:
            timestamp = int(attrs.get("unix", ""))
        except ValueError:
            return Text(*children)
        return Time(timestamp, fmt=attrs.get("format", ""), text=Text(*children))
    if tag == "tg-reference" and (name := attrs.get("name")):
        return Ref(*children, name=name).with_(ReferenceOptions(kind="definition"))
    return None


def parse_telegram_html(source: str) -> Node[Inline]:
    fragment = html5lib.parseFragment(source, treebuilder="etree", namespaceHTMLElements=False)
    parts: list[Content[Inline]] = []
    if fragment.text:
        parts.append(fragment.text)
    for element in fragment:
        parts.extend(html_element_parts(element))
        if element.tail:
            parts.append(element.tail)
    return Text(*parts)


def html_element_parts(element: Element[str]) -> list[Content[Inline]]:
    if not isinstance(element.tag, str):
        return []
    tag = element.tag.lower()
    if tag == "br":
        return ["\n"]
    nested: list[Content[Inline]] = []
    if element.text:
        nested.append(element.text)
    for child in element:
        nested.extend(html_element_parts(child))
        if child.tail:
            nested.append(child.tail)
    built = wrap_html_tag(tag, dict(element.attrib), nested)
    return [built] if built is not None else []


@lru_cache(maxsize=2)
def markdown_parser(telegram_v2: bool = False) -> MarkdownIt:
    options = {"strikethrough_single_tilde": True} if telegram_v2 else {}
    parser = MarkdownIt("commonmark", options).enable("strikethrough").disable("html_inline")

    def spoiler_rule(state: StateInline, silent: bool) -> bool:
        start = state.pos
        if not state.src.startswith("||", start):
            return False
        end = state.src.find("||", start + 2)
        if end <= start + 2:
            return False
        if silent:
            return True
        token = state.push("spoiler", "span", 0)
        token.content = state.src[start + 2 : end]
        state.pos = end + 2
        return True

    parser.inline.add_terminator_char("|")
    parser.inline.ruler.before("emphasis", "spoiler", spoiler_rule)
    return parser


def parse_inline_md(source: str) -> Node[Inline]:
    return parse_inline_markdown(source, telegram_v2=False)


def parse_telegram_markdown_v2(source: str) -> Node[Inline]:
    return parse_inline_markdown(source, telegram_v2=True)


def parse_inline_markdown(source: str, *, telegram_v2: bool) -> Node[Inline]:
    if telegram_v2:
        source = source.replace("\r", "")
    parser = markdown_parser(telegram_v2)
    inline_tokens = parser.parseInline(source)[0].children or []

    children: list[Content[Inline]] = []
    stack: list[tuple[str, dict[str, Any], list[Content[Inline]]]] = []

    def append(value: Content[Inline]) -> None:
        (stack[-1][2] if stack else children).append(value)

    for token in inline_tokens:
        if token.nesting == 1:
            stack.append((token.tag, dict(token.attrs or {}), []))
        elif token.nesting == -1:
            if not stack:
                continue
            tag, attrs, nested = stack.pop()
            if tag == "a":
                append(Link(*nested, url=attrs.get("href", "")))
            elif tag == "em":
                append(Bold(*nested) if telegram_v2 and token.markup == "*" else Italic(*nested))
            elif tag == "strong":
                if telegram_v2 and token.markup == "__":
                    append(Underline(*nested))
                else:
                    append(Bold(*nested))
            elif tag == "s":
                append(Strike(*nested))
            else:
                append(Text(*nested))
        elif token.type == "text":
            append(token.content)
        elif token.type == "code_inline":
            append(Code(token.content))
        elif token.type == "spoiler":
            append(Spoiler(parse_inline_markdown(token.content, telegram_v2=telegram_v2)))
        elif telegram_v2 and token.type == "image":
            attrs = dict(token.attrs or {})
            src = attrs.get("src", "")
            if isinstance(src, str) and src.startswith("tg://emoji?id="):
                append(
                    Emoji(
                        parse_inline_markdown(token.content, telegram_v2=True),
                        identifier=src.removeprefix("tg://emoji?id="),
                    )
                )
            elif isinstance(src, str) and src.startswith("tg://time?"):
                params = parse_qs(urlsplit(src).query)
                timestamp = params.get("unix", [""])[0]
                if timestamp.isdecimal():
                    fmt = params.get("format", [None])[0]
                    append(Time(int(timestamp), fmt=fmt, text=parse_inline_markdown(token.content, telegram_v2=True)))
                else:
                    append(token.content)
            else:
                append(token.content)
        elif token.type in ("softbreak", "hardbreak"):
            append("\n")

    return Text(*children)
