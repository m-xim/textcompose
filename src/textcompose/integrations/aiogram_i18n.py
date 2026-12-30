"""Markup translation support for aiogram-i18n contexts."""

from collections.abc import Callable
from typing import Any

from textcompose.core.errors import ComposeError
from textcompose.nodes.inline._internal.string_source import InterpolatedString, format_interpolated


def _gettext(core: Any, gettext: Callable[[str], str], key: str, params: dict[str, Any]) -> InterpolatedString:
    """Keep Python format fields separate for gettext catalogs."""
    from aiogram_i18n.exceptions import KeyNotFoundError

    try:
        template = gettext(key)
    except KeyError:
        if core.raise_key_error:
            raise KeyNotFoundError(key) from None
        template = key
    return format_interpolated(template, params)


def translate_markup(context: Any, key: str, locale: str | None, params: dict[str, Any]) -> InterpolatedString | None:
    """Get a rendered translation string for markup parsing.

    Template backends such as Fluent should escape each dynamic text
    interpolation before returning the completed markup string. GNU gettext
    exposes the template through ``gettext`` instead, so its format fields are
    retained separately for the markup parser.
    """
    from aiogram_i18n import I18nContext

    if not isinstance(context, I18nContext):
        raise ComposeError("Expected an aiogram-i18n I18nContext")
    core = context.core
    actual_locale = core.get_locale(locale=locale or context.locale)

    # GNU catalogs expose the source template before Python formatting.
    get_translator = getattr(core, "get_translator", None)
    if callable(get_translator):
        catalog = get_translator(locale=actual_locale)
        gettext = getattr(catalog, "gettext", None)
        if callable(gettext):
            return _gettext(core, gettext, key, params)

    # Fluent and Jinja return a rendered string. Their template functions or
    # autoescaping must protect dynamic values before this string is parsed.
    get = getattr(core, "get", None)
    if not callable(get):
        raise ComposeError(f"aiogram-i18n core {type(core).__name__} does not provide get()")
    value = get(key, actual_locale, **params)
    if not isinstance(value, str):
        raise ComposeError(f"aiogram-i18n returned {type(value).__name__}; expected a string")
    return InterpolatedString(text=value) if value else None
