from collections.abc import Callable, Iterable
from typing import Any

from aiogram_i18n import I18nContext
from aiogram_i18n.exceptions import KeyNotFoundError

from textcompose.core.errors import ComposeError
from textcompose.nodes.inline._internal.string_source import format_interpolated, split_interpolated
from textcompose.nodes.inline.markup_format import MarkupPart


def _gettext_parts(core: Any, gettext: Callable[[str], str], key: str, params: dict[str, Any]) -> Iterable[MarkupPart]:
    try:
        template = gettext(key)
    except KeyError:
        if core.raise_key_error:
            raise KeyNotFoundError(key) from None
        template = key
    return split_interpolated(format_interpolated(template, params))


class AiogramI18n:
    """Adapt an ``aiogram_i18n.I18nContext`` for ``Tr`` and markup translation."""

    __slots__ = ("context",)

    def __init__(self, context: I18nContext) -> None:
        if not isinstance(context, I18nContext):
            raise ComposeError("Expected an aiogram-i18n I18nContext")
        self.context = context

    def get(self, key: str, locale: str | None = None, /, **params: Any) -> str:
        return self.context.get(key, locale, **params)

    def get_markup_parts(self, key: str, locale: str | None = None, /, **params: Any) -> Iterable[MarkupPart]:
        core = self.context.core
        actual_locale = core.get_locale(locale=locale or self.context.locale)

        get_translator = getattr(core, "get_translator", None)
        if callable(get_translator):
            catalog = get_translator(locale=actual_locale)
            gettext = getattr(catalog, "gettext", None)
            if callable(gettext):
                return _gettext_parts(core, gettext, key, params)

        get = getattr(core, "get", None)
        if not callable(get):
            raise ComposeError(f"aiogram-i18n core {type(core).__name__} does not provide get()")
        value = get(key, actual_locale, **params)
        if not isinstance(value, str):
            raise ComposeError(f"aiogram-i18n returned {type(value).__name__}; expected a string")
        return (value,) if value else ()
