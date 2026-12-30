"""Backend-independent translation contract for markup input."""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from inspect import getattr_static
from typing import Any, Protocol

from textcompose.core.errors import ComposeError
from textcompose.nodes.inline._internal.string_source import InterpolatedString, format_interpolated


@dataclass(frozen=True, slots=True)
class MarkupValue:
    """An interpolated value, kept separate from translated markup."""

    text: str


class MarkupTranslator(Protocol):
    """Translate with original parameters, returning markup and value fragments.

    Plain strings are trusted markup. Wrap each interpolated value in
    ``MarkupValue``. The original parameters are supplied unchanged, so a
    backend may use them in selectors before constructing the fragments.
    """

    def get_markup_parts(self, key: str, locale: str | None, /, **params: Any) -> Iterable[str | MarkupValue]: ...


class TemplateMarkupTranslator:
    """Adapt a backend that selects Python format strings using original parameters.

    ``lookup`` receives ``key``, ``locale``, and the unchanged keyword
    parameters. It returns a selected format string, which this adapter formats
    only after selection. The same adapter works with ordinary ``Tr`` nodes.
    """

    def __init__(self, lookup: Callable[..., str]) -> None:
        self.lookup = lookup

    def get(self, key: str, locale: str | None = None, /, **params: Any) -> str:
        return self.lookup(key, locale, **params).format_map(params)

    def get_markup_parts(self, key: str, locale: str | None, /, **params: Any) -> Iterable[str | MarkupValue]:
        result = format_interpolated(self.lookup(key, locale, **params), params)
        if not result.values:
            return (result.text,)
        pattern = re.compile("|".join(re.escape(token) for token in result.values))
        pieces: list[str | MarkupValue] = []
        position = 0
        for match in pattern.finditer(result.text):
            pieces.append(result.text[position : match.start()])
            pieces.append(MarkupValue(result.values[match.group()]))
            position = match.end()
        pieces.append(result.text[position:])
        return pieces


def translate_markup(
    translator: Any, key: str, locale: str | None, params: dict[str, Any]
) -> InterpolatedString | None:
    """Translate without confusing markup syntax with interpolated values."""
    # Avoid dynamic attribute factories such as aiogram's MagicProxy while
    # allowing methods attached to an instance as well as descriptors.
    missing = object()
    if getattr_static(translator, "get_markup_parts", missing) is not missing:
        method = translator.get_markup_parts
        if not callable(method):
            raise ComposeError("get_markup_parts must be callable")
        result = InterpolatedString()
        fragments: list[str] = []
        for part in method(key, locale, **params):
            if isinstance(part, MarkupValue):
                if not isinstance(part.text, str):
                    raise ComposeError("MarkupValue.text must be a string")
                fragments.append(result.add(part.text))
            elif isinstance(part, str):
                fragments.append(part)
            else:
                raise ComposeError("get_markup_parts must yield strings or MarkupValue")
        result.text = "".join(fragments)
        return result if result.text else None

    try:
        from aiogram_i18n import I18nContext
    except ImportError:
        I18nContext = None
    if I18nContext is not None and isinstance(translator, I18nContext):
        from textcompose.integrations.aiogram_i18n import translate_markup as translate_aiogram

        return translate_aiogram(translator, key, locale, params)

    # A template backend may return markup whose parameter values it has
    # already escaped. That complete string is the parser input.
    get_fn = getattr(translator, "get", translator)
    if not callable(get_fn):
        raise ComposeError("A translator used with markup must be callable or provide get()")
    text = get_fn(key, locale, **params) if locale is not None else get_fn(key, **params)
    if not isinstance(text, str):
        raise ComposeError(f"A markup translator must return str, got {type(text).__name__}")
    return InterpolatedString(text=text) if text else None
