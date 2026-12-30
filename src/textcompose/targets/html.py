import re
from collections.abc import Mapping
from html import escape, unescape

from lxml import html

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def clean_text(value: str) -> str:
    return _CONTROL_CHARS_RE.sub("", value)


def serialize(node: html.HtmlElement) -> str:
    result = html.tostring(node, encoding="unicode", with_tail=False)
    return result[13:-14] if node.tag == "tc-fragment" else result


def escape_text(value: str) -> str:
    return escape(clean_text(value), quote=False).replace("&gt;", ">")


def escape_attribute(value: str) -> str:
    return escape(clean_text(value), quote=True).replace("&#x27;", "'")


def element(tag: str, content: str | None = "", *, attrs: Mapping[str, str] | None = None) -> str:
    if content is None:
        return ""
    node = html.fromstring(f"<tc-fragment>{clean_text(content)}</tc-fragment>") if content else html.Element(tag)
    node.tag = tag
    node.attrib.update({name: unescape(value) for name, value in (attrs or {}).items()})
    return serialize(node)


def fragment(content: str) -> str:
    return serialize(html.fromstring(f"<tc-fragment>{clean_text(content)}</tc-fragment>"))
