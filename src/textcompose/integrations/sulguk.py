from typing import Any

from lxml import html
from sulguk import SULGUK_PARSE_MODE

from textcompose.core.node import Kind
from textcompose.core.runtime.frame import Frame
from textcompose.targets.html import serialize
from textcompose.targets.telegram.html import TelegramHTML


def preserve_line_breaks(markup: str) -> str:
    root = html.fragment_fromstring(markup, create_parent="tc-fragment") if markup else html.Element("tc-fragment")
    for node in list(root.iter()):
        if node.tag != "pre" and not any(p.tag == "pre" for p in node.iterancestors()):
            parts = (node.text or "").split("\n")
            node.text = parts[0]
            for index, part in enumerate(parts[1:]):
                br = html.Element("br")
                br.tail = part
                node.insert(index, br)
        if not any(p.tag == "pre" for p in node.iterancestors()):
            parts = (node.tail or "").split("\n")
            node.tail = parts[0]
            last = node
            for part in parts[1:]:
                br = html.Element("br")
                br.tail = part
                last.addnext(br)
                last = br
    return serialize(root)


class SulgukHTML(TelegramHTML):
    """Produce HTML for Sulguk's aiogram request middleware."""

    parse_mode = SULGUK_PARSE_MODE

    def pack_root(self, value: Any, root_kind: type[Kind] | None, frame: Frame) -> str:
        return preserve_line_breaks(super().pack_root(value, root_kind, frame))

    _frame_independent_pack_root = pack_root
