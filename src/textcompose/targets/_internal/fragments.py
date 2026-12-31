from typing import Any


def merge_fragments(parts: list[Any], sep: str = "") -> Any:
    """Flatten nested fragment lists, drop empty values, and coalesce adjacent plain `str` segments."""
    if not parts:
        return None
    if len(parts) == 1 and not isinstance(parts[0], list):
        single = parts[0]
        return None if single is None or single == "" else single

    flat: list[Any] = []
    for idx, part in enumerate(parts):
        if idx > 0 and sep:
            flat.append(sep)
        if isinstance(part, list):
            flat.extend(part)
        else:
            flat.append(part)

    merged: list[Any] = []
    for item in flat:
        if item is None or item == "":
            continue
        if type(item) is str and merged and type(merged[-1]) is str:
            merged[-1] = merged[-1] + item
        else:
            merged.append(item)

    if not merged:
        return None
    if len(merged) == 1:
        return merged[0]
    return merged
