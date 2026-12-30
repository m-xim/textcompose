from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Literal

from textcompose.core.errors import ComposeError
from textcompose.core.node import Inline, Lazy, Node
from textcompose.core.runtime.frame import Fn, Frame

if TYPE_CHECKING:
    from jinja2 import Environment

    from textcompose.core.compiler import Compiler
else:
    Environment = Any


class Jinja(Node[Inline]):
    """Render a Jinja source using render data and an optional environment."""

    def __init__(
        self,
        source: str,
        *,
        environment: Environment | None = None,
        markup: Literal["html"] | None = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.source = source
        self.template: str | None = None
        self.environment = environment
        self.markup = markup

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        # Jinja is an optional dependency and is loaded only for this node.
        try:
            from jinja2 import Environment, pass_context
            from jinja2.runtime import Context as JinjaContext
        except ImportError as exc:
            raise ComposeError("Jinja requires the textcompose[jinja] extra") from exc
        if self.markup not in (None, "html"):
            raise ComposeError(f"Unsupported Jinja markup: {self.markup!r}")
        if self.markup == "html" and not compiler.fmt.accepts_html_markup:
            raise ComposeError("Jinja HTML markup requires an HTML target")
        # Markup is supplied by the optional Jinja dependency; keep it lazy with Jinja itself.
        from markupsafe import Markup as JinjaMarkup

        base_context_cls: Any = self.environment.context_class if self.environment is not None else JinjaContext

        class FrameContext(base_context_cls):
            tc_frame: Frame

            def derived(self, locals: dict[str, Any] | None = None) -> Any:
                rv = super().derived(locals)
                rv.tc_frame = self.tc_frame
                return rv

        fmt = compiler.fmt
        html = self.markup == "html"
        original_finalize = self.environment.finalize if self.environment is not None else None
        orig_expects_ctx = getattr(original_finalize, "jinja_pass_arg", None) is not None

        @pass_context
        def finalize(ctx: Any, value: Any) -> Any:
            if original_finalize is not None:
                value = original_finalize(ctx, value) if orig_expects_ctx else original_finalize(value)
            frame: Frame = ctx.tc_frame
            invoker, _ = fmt.get_data_rule_invoker(type(value))
            if invoker is not None:
                value = invoker(value, frame)
            if isinstance(value, Node):
                if html:
                    result = compiler.render_live_node(value, frame, expected_kind=Inline)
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

        env = (self.environment or Environment()).overlay(autoescape=html, finalize=finalize)
        env.context_class = FrameContext
        if env.is_async:
            raise ComposeError("Async Jinja environments are not supported")
        if self.template is not None:
            template = env.get_template(self.template)
        elif self.source is not None:
            template = env.from_string(self.source)
        else:
            raise ComposeError("Jinja requires either template or source")
        markup = self.markup

        def evaluate(frame: Frame) -> str:
            if not isinstance(frame.data, Mapping):
                raise ComposeError("Jinja requires mapping render data")
            ctx: Any = template.new_context({**frame.data, "env": frame.env, "loop": frame.loop})
            ctx.tc_frame = frame
            try:
                result = env.concat(template.root_render_func(ctx))  # type: ignore[arg-type]
            except Exception:
                env.handle_exception()
            return JinjaMarkup(result) if markup == "html" else result

        return compiler.bind_text_formatter(evaluate, expected_kind=Inline, apply_rules=False)


class JinjaTemplate(Jinja):
    """Render a named template using the supplied Jinja environment's loader."""

    def __init__(
        self,
        name: str,
        *,
        environment: Environment,
        markup: Literal["html"] | None = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(name, environment=environment, markup=markup, when=when)
        self.template = name
