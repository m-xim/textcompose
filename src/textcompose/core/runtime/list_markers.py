from collections.abc import Callable
from enum import StrEnum


class ListMarkerStyle(StrEnum):
    DECIMAL = "1"
    LOWER_ALPHA = "a"
    UPPER_ALPHA = "A"
    LOWER_ROMAN = "i"
    UPPER_ROMAN = "I"


def to_roman(num: int) -> str:
    if num <= 0:
        return str(num)
    pairs = (
        (1000, "m"),
        (900, "cm"),
        (500, "d"),
        (400, "cd"),
        (100, "c"),
        (90, "xc"),
        (50, "l"),
        (40, "xl"),
        (10, "x"),
        (9, "ix"),
        (5, "v"),
        (4, "iv"),
        (1, "i"),
    )
    out: list[str] = []
    rem = num
    for val, sym in pairs:
        while rem >= val:
            out.append(sym)
            rem -= val
    return "".join(out)


def to_alpha(num: int) -> str:
    if num <= 0:
        return str(num)
    chars: list[str] = []
    n = num
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("a") + rem))
    return "".join(reversed(chars))


def format_list_marker(
    *,
    index: int,
    ordered: bool,
    style: ListMarkerStyle | str | Callable[[int], str],
    checked: bool | None,
    bullet: str = "•",
) -> str:
    if checked is True:
        box = "[x]"
    elif checked is False:
        box = "[ ]"
    else:
        box = ""

    if not ordered:
        return f"{bullet} {box}".rstrip()

    if callable(style):
        return f"{style(index)} {box}".rstrip()

    match style:
        case ListMarkerStyle.LOWER_ALPHA:
            num_str = f"{to_alpha(index)}."
        case ListMarkerStyle.UPPER_ALPHA:
            num_str = f"{to_alpha(index).upper()}."
        case ListMarkerStyle.LOWER_ROMAN:
            num_str = f"{to_roman(index)}."
        case ListMarkerStyle.UPPER_ROMAN:
            num_str = f"{to_roman(index).upper()}."
        case _:
            num_str = f"{index}."
    return f"{num_str} {box}".rstrip()
