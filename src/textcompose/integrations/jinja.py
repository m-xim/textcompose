from collections.abc import Mapping
from contextvars import ContextVar
from threading import RLock
from typing import TYPE_CHECKING, Any, Literal

from textcompose.core.errors import ComposeError
from textcompose.core.node import Inline, Lazy, Node
from textcompose.core.runtime.frame import Fn, Frame

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class Jinja(Node[Inline]):
    """Render a Jinja source using render data and the render environment."""

    def __init__(
        self,
        source: str,
        *,
        markup: Literal["html"] | None = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.source = source
        self.template: str | None = None
        self.markup = markup

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        # Jinja is an optional dependency and is loaded only for this node.
        try:
            from jinja2 import Environment, pass_context
        except ImportError as exc:
            raise ComposeError("Jinja requires the textcompose[jinja] extra") from exc
        if self.markup not in (None, "html"):
            raise ComposeError(f"Unsupported Jinja markup: {self.markup!r}")
        if self.markup == "html" and not compiler.fmt.accepts_html_markup:
            raise ComposeError("Jinja HTML markup requires an HTML target")
        # Markup is supplied by the optional Jinja dependency; keep it lazy with Jinja itself.
        from markupsafe import Markup as JinjaMarkup

        source, template_name = self.source, self.template
        fmt = compiler.fmt
        html = self.markup == "html"
        default_env = Environment()
        cache: list[tuple[Any, Any, Any]] = []
        lock = RLock()
        current_frame: ContextVar[Frame] = ContextVar("textcompose_jinja_frame")

        def prepare(base_env: Any) -> tuple[Any, Any]:
            original_finalize = base_env.finalize
            orig_expects_ctx = getattr(original_finalize, "jinja_pass_arg", None) is not None

            @pass_context
            def finalize(ctx: Any, value: Any) -> Any:
                if original_finalize is not None:
                    value = original_finalize(ctx, value) if orig_expects_ctx else original_finalize(value)
                frame = current_frame.get()
                invoker, _ = fmt.get_data_rule_invoker(type(value))
                if invoker is not None:
                    value = invoker(value, frame)
                if isinstance(value, Node):
                    if html:
                        raw_fragment = compiler.render_live_node(value, frame, expected_kind=Inline)
                        result = fmt.pack_root(raw_fragment, Inline, frame) if raw_fragment is not None else ""
                        if not isinstance(result, str):
                            raise ComposeError("Jinja cannot interpolate native output objects")
                        return JinjaMarkup(result)
                    # Importing Compiler at module load would create a cycle through the inline node registry.
                    from textcompose.core.compiler import Compiler
                    from textcompose.targets.plain import Plain

                    result = Compiler(Plain()).render_live_node(value, frame, expected_kind=Inline)
                    if not isinstance(result, str):
                        raise ComposeError("Jinja cannot interpolate native output objects")
                    return result
                if fmt.native_types and isinstance(value, fmt.native_types):
                    raise ComposeError("Jinja cannot interpolate native output objects")
                return value

            # Bytecode depends on autoescape and finalize, which differ from the base environment.
            env = base_env.overlay(autoescape=html, finalize=finalize, bytecode_cache=None)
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

        markup = self.markup

        def evaluate(frame: Frame) -> str:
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
            token = current_frame.set(frame)
            try:
                try:
                    result = env.concat(template.root_render_func(ctx))
                except Exception:
                    env.handle_exception()
            finally:
                current_frame.reset(token)
            return JinjaMarkup(result) if markup == "html" else result

        return compiler.bind_text_formatter(evaluate, expected_kind=Inline, apply_rules=False)


class JinjaTemplate(Jinja):
    """Render a named template using the render environment’s loader."""

    def __init__(
        self,
        name: str,
        *,
        markup: Literal["html"] | None = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(name, markup=markup, when=when)
        self.template = name
