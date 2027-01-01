from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Final

from textcompose.core.errors import ComposeError
from textcompose.core.format import Target
from textcompose.core.node import Block, Kind, Lazy, Node
from textcompose.core.registry import renders
from textcompose.core.runtime.frame import Const, Fn, Frame

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class Native[K: Kind = Block](Node[K], dual_kind=True):
    """Deferred platform-native model constructor (`Native(Model, **fields)`).

    Defaults to `Block`; use `Native[Inline](...)` for inline objects. Keyword arguments
    are passed to the model.

    Raises `ComposeError` if evaluated in a format whose `native_types` do not include `model`.
    """

    def __init__(
        self,
        model: Callable[..., Any],
        /,
        *,
        when: Lazy[bool] | None = None,
        **fields: Any,
    ) -> None:
        super().__init__(when=when)
        self.model: Final = model
        self.fields: Final = fields

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        native_types = compiler.fmt.native_types
        if not native_types or not (isinstance(self.model, type) and issubclass(self.model, native_types)):
            model_name = getattr(self.model, "__name__", repr(self.model))
            raise ComposeError(f"Native({model_name}) is not compatible with format {type(compiler.fmt).__name__}")

        field_fns: list[tuple[str, Fn]] = []

        for k, v in self.fields.items():
            if isinstance(v, Node):
                ffn = compiler.compile_node(v)
            elif isinstance(v, (list, tuple)):
                elem_specs: list[tuple[Fn, bool]] = []
                list_const = True
                for elem in v:
                    if isinstance(elem, Node):
                        efn = compiler.compile_node(elem)
                        is_node = True
                    else:
                        efn = compiler.compile_raw(elem)
                        is_node = False
                    if not isinstance(efn, Const):
                        list_const = False
                    elem_specs.append((efn, is_node))
                espec_tuple = tuple(elem_specs)

                def eval_list(frame: Frame, _es: tuple[tuple[Fn, bool], ...] = espec_tuple) -> list[Any]:
                    out_list: list[Any] = []
                    for efn, is_node in _es:
                        r = efn(frame)
                        if not is_node or r is not None:
                            out_list.append(r)
                    return out_list

                ffn = Const(eval_list(Frame())) if list_const else eval_list
            else:
                ffn = compiler.compile_raw(v)

            field_fns.append((k, ffn))

        fields_tuple = tuple(field_fns)

        def render_fields(frame: Frame) -> dict[str, Any]:
            return {k: fn(frame) for k, fn in fields_tuple}

        fields = compiler.fold(render_fields, *(fn for _, fn in fields_tuple))
        return compiler.compile_renders(self, {"model": Const(self.model), "fields": fields})

    @renders(Target)
    def render_native(self, model: Callable[..., Any], fields: dict[str, Any]) -> Any:
        return model(**fields)
