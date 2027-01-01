from typing import Any, Literal, TypedDict

type Align = Literal["left", "center", "right"]
type VerticalAlign = Literal["top", "middle", "bottom"]


class RenderedCell(TypedDict):
    text: Any
    header: bool
    align: Align | None
    valign: VerticalAlign | None
    colspan: int
    rowspan: int
