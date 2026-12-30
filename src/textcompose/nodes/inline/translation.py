from typing import TYPE_CHECKING, Any, Final

from textcompose.core.errors import RenderError
from textcompose.core.format import Target
from textcompose.core.node import Inline, Lazy, Node
from textcompose.core.registry import renders
from textcompose.core.runtime.frame import Const, Env, Fn, Frame

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class Tr(Node[Inline]):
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
        accepts_html = compiler.fmt.accepts_html_markup
        escape = compiler.fmt.escape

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
                if not is_node and isinstance(val, str) and accepts_html:
                    val = escape(val)
                resolved_params[pname] = val
            return resolved_params

        return compiler.compile_renders(
            self,
            {"key": Const(key), "locale": loc_fn or Const(None), "params": render_params},
        )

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
        return text if fmt.accepts_html_markup else fmt.escape(str(text))
