from typing import TYPE_CHECKING, Annotated, Final

from textcompose.core.errors import ComposeError
from textcompose.core.node import Block, Content, Inline, Lazy, Node
from textcompose.core.require import Require
from textcompose.core.runtime.frame import NONE_CONST, Fn

if TYPE_CHECKING:
    from textcompose.core.compiler import Compiler


class Map(Node[Block]):
    """Geolocation map block (`coords=(lat, lon)`)."""

    def __init__(
        self,
        coords: Annotated[Lazy[tuple[float, float]], Require(raw=True)],
        *,
        zoom: Lazy[int] = 15,
        caption: Content[Inline] = None,
        when: Lazy[bool] | None = None,
    ) -> None:
        super().__init__(when=when)
        self.coords: Final = coords
        self.zoom: Final = zoom
        self.caption: Final = caption

    def compile(self, compiler: Compiler, required_slots: dict[str, Fn] | None = None) -> Fn:
        if required_slots is None:
            raise ComposeError("Map.compile requires evaluated required_slots")
        coords_fn = compiler.transform(required_slots["coords"], lambda rc: (float(rc[0]), float(rc[1])))
        zoom_fn = compiler.transform(
            compiler.compile_param(self.zoom), lambda value: int(value) if value is not None else 15
        )
        cap_fn = compiler.compile_child(self.caption, expected_kind=Inline) if self.caption is not None else NONE_CONST
        return compiler.compile_renders(self, {"coords": coords_fn, "zoom": zoom_fn, "caption": cap_fn})
