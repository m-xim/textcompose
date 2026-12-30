from typing import Any, Literal, TypedDict


class RenderedCell(TypedDict):
    text: Any
    header: bool
    align: Literal["left", "center", "right"] | None
    valign: Literal["top", "middle", "bottom"] | None
    colspan: int
    rowspan: int
