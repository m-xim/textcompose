"""Compile literal formatting widgets into a single HTML DOM fragment."""

from lxml import html

from textcompose.core.format import Target
from textcompose.core.node import Node, Option
from textcompose.core.schema import build_binding_plan
from textcompose.nodes.blocks import Paragraph
from textcompose.nodes.inline import Bold, Italic, Mark, Spoiler, Strike, Underline
from textcompose.targets.html import clean_text, serialize
from textcompose.targets.telegram.html import TelegramHTML
from textcompose.targets.text import TextFormat

_WIDGETS = {
    Paragraph: (None, TelegramHTML.render_paragraph),
    Bold: ("b", TelegramHTML.render_bold),
    Italic: ("i", TelegramHTML.render_italic),
    Underline: ("u", TelegramHTML.render_underline),
    Strike: ("s", TelegramHTML.render_strike),
    Spoiler: ("tg-spoiler", TelegramHTML.render_spoiler),
    Mark: ("b", TelegramHTML.render_mark),
}
_ESCAPE = TelegramHTML.escape
_PACK = TelegramHTML.pack_root
_JOIN = TextFormat.join_inline
_APPLY_LIMITS = TextFormat.apply_limits
_COMPILE_EXPR = Target.compile_expr
_RESOLVE_OBJECT = Target.resolve_object
_COMPILE = Node.compile


def compile_literal_html(target: TelegramHTML, root: object) -> str | None:
    """Return serialized HTML, or None when normal compilation is required."""
    if (
        type(root) not in _WIDGETS
        or not target._escape_enabled
        or target._data_renders
        or target.native_types
        or getattr(target.escape, "__func__", None) is not _ESCAPE
        or getattr(target.pack_root, "__func__", None) is not _PACK
        or getattr(target.apply_limits, "__func__", None) is not _APPLY_LIMITS
        or getattr(target.join_inline, "__func__", None) is not _JOIN
        or getattr(target.compile_expr, "__func__", None) is not _COMPILE_EXPR
        or getattr(target.resolve_object, "__func__", None) is not _RESOLVE_OBJECT
        or str in target._resolves
        or target._resolves.get(object) != "resolve_object"
        or target._resolves_arity.get("resolve_object") != 1
    ):
        return None

    fragment = html.Element("tc-fragment")

    def append(parent: html.HtmlElement, item: object, *, at_root: bool = False) -> bool:
        if item is None:
            return True
        if type(item) is str:
            # Leave input preprocessing to the legacy parser for these controls.
            if "\r" in item or "\x00" in item:
                return False
            item = clean_text(item)
            if item:
                if len(parent):
                    parent[-1].tail = (parent[-1].tail or "") + item
                else:
                    parent.text = (parent.text or "") + item
            return True
        widget = _WIDGETS.get(type(item))
        if widget is None or not isinstance(item, (Paragraph, Bold, Italic, Underline, Strike, Spoiler, Mark)):
            return False
        if type(item) is Paragraph and not at_root:
            return False
        if item.when is not None or item._options or item._kind_override is not None:
            return False
        if getattr(item.compile, "__func__", None) is not _COMPILE:
            return False
        tag, renderer = widget
        plan = build_binding_plan(type(target), type(item), option_base=Option)
        if plan.side != "format" or getattr(getattr(target, plan.method_name), "__func__", None) is not renderer:
            return False
        element = html.Element(tag) if tag else parent
        if not all(append(element, child) for child in item.content):
            return False
        if tag and (len(element) or element.text):
            parent.append(element)
        return True

    return serialize(fragment) if append(fragment, root, at_root=True) else None
