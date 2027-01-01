from collections.abc import Callable, Iterable
from inspect import getattr_static
from typing import TYPE_CHECKING, Any, Final, Protocol

from textcompose.core.errors import ComposeError, RenderError
from textcompose.core.format import Target
from textcompose.core.node import Inline, Lazy, Node
from textcompose.core.registry import renders
from textcompose.core.runtime.frame import Const, Env, Fn, Frame
from textcompose.nodes.inline._internal.string_source import (
    InterpolatedString,
    StringSource,
    collect_markup_parts,
    format_interpolated,
    split_interpolated,
)
from textcompose.nodes.inline.markup_format import MarkupPart

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class MarkupTranslator(Protocol):
    """Translate with original parameters, returning trusted markup and ``(text, False)`` value fragments."""

    def get_markup_parts(self, key: str, locale: str | None, /, **params: Any) -> Iterable[MarkupPart]: ...


class TemplateMarkupTranslator:
    """Adapt a Python format-string lookup into a ``Tr`` and ``MarkupTranslator`` backend."""

    __slots__ = ("lookup",)

    def __init__(self, lookup: Callable[..., str]) -> None:
        self.lookup = lookup

    def get(self, key: str, locale: str | None = None, /, **params: Any) -> str:
        return self.lookup(key, locale, **params).format_map(params)

    def get_markup_parts(self, key: str, locale: str | None, /, **params: Any) -> Iterable[MarkupPart]:
        return split_interpolated(format_interpolated(self.lookup(key, locale, **params), params))


def _translate_markup(
    translator: Any, key: str, locale: str | None, params: dict[str, Any]
) -> InterpolatedString | None:
    missing = object()
    if getattr_static(translator, "get_markup_parts", missing) is not missing:
        method = translator.get_markup_parts
        if not callable(method):
            raise ComposeError("get_markup_parts must be callable")
        return collect_markup_parts(method(key, locale, **params), error_prefix="get_markup_parts")

    get_fn = getattr(translator, "get", translator)
    if not callable(get_fn):
        raise ComposeError("A translator used with markup must be callable or provide get()")
    text = get_fn(key, locale, **params) if locale is not None else get_fn(key, **params)
    if not isinstance(text, str):
        raise ComposeError(f"A markup translator must return str, got {type(text).__name__}")
    return InterpolatedString(text=text) if text else None


class Tr(Node[Inline], StringSource):
    """i18n translation node reading `frame.env.i18n` or `frame.env.translator`.

    An empty dynamic parameter suppresses the entire translation (`None`).
    """

    def __init__(
        self,
        key: str,
        /,
        *,
        locale: Lazy[str | None] = None,
        when: Lazy[bool] | None = None,
        **params: Any,
    ) -> None:
        super().__init__(when=when)
        self.key: Final = key
        self.locale: Final = locale
        self.params: Final = params

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        key = self.key
        loc_fn = compiler.compile_raw(self.locale) if self.locale is not None else None

        param_entries: list[tuple[str, Fn, bool]] = []
        for pname, pexpr in self.params.items():
            if isinstance(pexpr, Node):
                param_entries.append((pname, compiler.compile_child(pexpr, expected_kind=Inline), True))
            else:
                param_entries.append((pname, compiler.compile_raw(pexpr), False))
        entries_tuple = tuple(param_entries)

        def render_params(frame: Frame) -> dict[str, Any] | None:
            resolved_params: dict[str, Any] = {}
            for pname, pfn, is_node in entries_tuple:
                val = pfn(frame)
                if not is_node and isinstance(val, str) and not val:
                    val = None
                if val is None:
                    return None
                resolved_params[pname] = val
            return resolved_params

        return compiler.compile_renders(
            self,
            {"key": Const(key), "locale": loc_fn or Const(None), "params": render_params},
        )

    def compile_string(self, compiler: Compiler) -> Fn:
        if any(isinstance(value, Node) for value in self.params.values()):
            raise ComposeError("Tr used as markup source does not support Node parameters")
        entries = tuple((name, compiler.compile_raw(value)) for name, value in self.params.items())
        locale_fn = compiler.compile_raw(self.locale) if self.locale is not None else None
        condition = compiler.compile_raw(self.when) if self.when is not None else None
        key = self.key

        def evaluate(frame: Frame):
            if condition is not None and not condition(frame):
                return None
            params: dict[str, Any] = {}
            for name, get_value in entries:
                value = get_value(frame)
                if value is None or (isinstance(value, str) and not value):
                    return None
                params[name] = value
            translator = getattr(frame.env, "translator", None) or getattr(frame.env, "i18n", None)
            if translator is None:
                raise RenderError(f"Tr({key!r}): no 'i18n' or 'translator' service provided in render env")
            locale = locale_fn(frame) if locale_fn is not None else None
            return _translate_markup(translator, key, locale, params)

        return evaluate

    @renders(Target)
    def render_translation(
        self, key: str, locale: str | None, params: dict[str, Any] | None, env: Env, fmt: Target[Any]
    ) -> Any:
        translator = getattr(env, "translator", None) or getattr(env, "i18n", None)
        if translator is None:
            raise RenderError(f"Tr({key!r}): no 'i18n' or 'translator' service provided in render env")
        if params is None:
            return None
        get_fn = getattr(translator, "get", translator)
        text = get_fn(key, locale, **params) if locale is not None else get_fn(key, **params)
        if not text:
            return None
        return fmt.escape(str(text))
