from collections.abc import Mapping
from contextvars import ContextVar
from threading import RLock
from typing import TYPE_CHECKING, Any

from textcompose.core.errors import ComposeError
from textcompose.core.node import Inline, Lazy, Node
from textcompose.core.runtime.frame import Fn, Frame
from textcompose.nodes.inline._internal.string_source import InterpolatedString, StringSource

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class Jinja(Node[Inline], StringSource):
    """Render a Jinja source using render data and the render environment.

    Wrap with `nodes.TelegramHTML(Jinja(...))`, `nodes.Md(Jinja(...))`, or `Markup(Jinja(...), format=...)`
    when the Jinja template contains markup; dynamic `{{ ... }}` substitutions are kept literal so
    user values cannot inject markup.
    """

    def __init__(
        self,
        source: str,
        *,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.source = source
        self.template: str | None = None

    def _build_evaluator(self, compiler: Compiler, *, as_markup_source: bool) -> Fn:
        try:
            from jinja2 import Environment, pass_context
        except ImportError as exc:
            raise ComposeError("Jinja requires the textcompose[jinja] extra") from exc

        source, template_name = self.source, self.template
        fmt = compiler.fmt
        condition = compiler.compile_raw(self.when) if (as_markup_source and self.when is not None) else None
        default_env = Environment()
        cache: list[tuple[Any, Any, Any]] = []
        lock = RLock()
        current_state: ContextVar[tuple[Frame, InterpolatedString | None]] = ContextVar("textcompose_jinja_state")

        def prepare(base_env: Any) -> tuple[Any, Any]:
            original_finalize = base_env.finalize
            orig_expects_ctx = getattr(original_finalize, "jinja_pass_arg", None) is not None

            @pass_context
            def finalize(ctx: Any, value: Any) -> Any:
                if original_finalize is not None:
                    value = original_finalize(ctx, value) if orig_expects_ctx else original_finalize(value)
                frame, interpolated = current_state.get()
                invoker, _ = fmt.get_data_rule_invoker(type(value))
                if invoker is not None:
                    value = invoker(value, frame)
                if isinstance(value, Node):
                    if interpolated is not None:
                        raise ComposeError("Jinja used as markup source does not support Node values")
                    from textcompose.core.compiler import Compiler
                    from textcompose.targets.plain import Plain

                    result = Compiler(Plain()).render_live_node(value, frame, expected_kind=Inline)
                    if not isinstance(result, str):
                        raise ComposeError("Jinja cannot interpolate native output objects")
                    return result
                if fmt.native_types and isinstance(value, fmt.native_types):
                    raise ComposeError("Jinja cannot interpolate native output objects")
                if interpolated is not None:
                    if value is None:
                        return ""
                    text = str(value)
                    return text if text in interpolated.values else interpolated.add(text)
                return value

            env = base_env.overlay(autoescape=False, finalize=finalize, bytecode_cache=None)
            if env.is_async:
                raise ComposeError("Async Jinja environments are not supported")
            if template_name is not None:
                if env.loader is None:
                    raise ComposeError("JinjaTemplate requires a Jinja environment with a loader")
                template = env.get_template(template_name)
            elif source is not None:
                template = env.from_string(source)
            else:
                raise ComposeError("Jinja requires either template or source")
            return env, template

        def evaluate(frame: Frame) -> Any:
            if condition is not None and not condition(frame):
                return None
            if not isinstance(frame.data, Mapping):
                raise ComposeError("Jinja requires mapping render data")
            base_env = getattr(frame.env, "jinja_env", None)
            if base_env is None:
                base_env = default_env
            if not isinstance(base_env, Environment):
                raise ComposeError("jinja_env must be a Jinja Environment")
            with lock:
                cached = next((entry for entry in cache if entry[0] is base_env), None)
                if cached is None:
                    env, template = prepare(base_env)
                    cache.append((base_env, env, template))
                    if len(cache) > 8:
                        cache.pop(0)
                else:
                    _, env, template = cached
            if template_name is not None:
                template = env.get_template(template_name)
            ctx: Any = template.new_context({**frame.data, "env": frame.env, "loop": frame.loop})
            interpolated = InterpolatedString() if as_markup_source else None
            token = current_state.set((frame, interpolated))
            try:
                try:
                    result = env.concat(template.root_render_func(ctx))
                except Exception:
                    env.handle_exception()
            finally:
                current_state.reset(token)
            if interpolated is not None:
                interpolated.text = result
                return interpolated
            return result

        return evaluate

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        return compiler.bind_text_formatter(
            self._build_evaluator(compiler, as_markup_source=False),
            expected_kind=Inline,
            apply_rules=False,
        )

    def compile_string(self, compiler: Compiler) -> Fn:
        return self._build_evaluator(compiler, as_markup_source=True)


class JinjaTemplate(Jinja):
    """Render a named template using the render environment’s loader."""

    def __init__(
        self,
        name: str,
        *,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(name, when=when)
        self.template = name
