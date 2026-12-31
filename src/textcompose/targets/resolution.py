from typing import Any

from textcompose.core.errors import ComposeError
from textcompose.core.format import Target
from textcompose.targets.gfm import GitHubFlavoredMarkdown
from textcompose.targets.plain import Plain
from textcompose.targets.telegram.entities import TelegramEntities
from textcompose.targets.telegram.html import TelegramHTML
from textcompose.targets.telegram.markdown_v2 import TelegramMarkdownV2

_DEFAULT_PLAIN = Plain()
_DEFAULT_HTML = TelegramHTML()
_DEFAULT_GFM = GitHubFlavoredMarkdown()
_DEFAULT_TELEGRAM_MARKDOWN_V2 = TelegramMarkdownV2()
_DEFAULT_TELEGRAM_ENTITIES = TelegramEntities()

_STRING_MODES: dict[str, Target[Any]] = {
    "plain": _DEFAULT_PLAIN,
    "html": _DEFAULT_HTML,
    "telegram_html": _DEFAULT_HTML,
    "gfm": _DEFAULT_GFM,
    "github_flavored_markdown": _DEFAULT_GFM,
    "telegram_markdown_v2": _DEFAULT_TELEGRAM_MARKDOWN_V2,
    "telegram_entities": _DEFAULT_TELEGRAM_ENTITIES,
    "entities": _DEFAULT_TELEGRAM_ENTITIES,
}


def resolve_target(fmt: type[Target[Any]] | Target[Any] | str | None) -> Target[Any]:
    """Resolve a target instance, class, name, or the default target."""
    if fmt is None:
        return _DEFAULT_PLAIN
    if isinstance(fmt, Target):
        return fmt
    if isinstance(fmt, type) and issubclass(fmt, Target):
        if fmt is Plain:
            return _DEFAULT_PLAIN
        if fmt is TelegramHTML:
            return _DEFAULT_HTML
        if fmt is GitHubFlavoredMarkdown:
            return _DEFAULT_GFM
        if fmt is TelegramMarkdownV2:
            return _DEFAULT_TELEGRAM_MARKDOWN_V2
        if fmt is TelegramEntities:
            return _DEFAULT_TELEGRAM_ENTITIES
        if (default := fmt._default_instance) is not None and type(default) is fmt:
            return default
        return fmt()
    if isinstance(fmt, str):
        key = fmt.strip().lower()
        if found := _STRING_MODES.get(key):
            return found
        raise ComposeError(
            f"Unknown target {fmt!r}; expected plain, html, telegram_html, telegram_entities, "
            "entities, gfm, github_flavored_markdown, or telegram_markdown_v2"
        )
    raise ComposeError(f"Invalid format {fmt!r}: expected Target subclass or instance")
