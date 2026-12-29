from typing import Any

import pytest

from textcompose.ext import Compiler, Const, Frame


def test_transform_folds_constant_and_keeps_raw_values() -> None:
    seen: list[Any] = []

    def operation(value: Any) -> Any:
        seen.append(value)
        return "" if value is None else value

    transformed = Compiler.transform(Const(None), operation)
    assert isinstance(transformed, Const)
    assert transformed.value == ""
    assert seen == [None]
    assert transformed(Frame()) == ""
    assert seen == [None]
    false_value = Compiler.transform(Const(False), lambda value: value)
    zero_value = Compiler.transform(Const(0), lambda value: value)
    assert isinstance(false_value, Const) and false_value.value is False
    assert isinstance(zero_value, Const) and zero_value.value == 0


def test_transform_dynamic_evaluates_input_once_per_render() -> None:
    calls: list[str] = []

    def source(frame: Frame) -> int:
        calls.append("source")
        return frame.data["value"]

    def double(value: int) -> int:
        calls.append("operation")
        return value * 2

    transformed = Compiler.transform(source, double)
    assert calls == []
    assert transformed(Frame(data={"value": 3})) == 6
    assert transformed(Frame(data={"value": 4})) == 8
    assert calls == ["source", "operation", "source", "operation"]


def test_transform_reports_constant_error_during_compilation() -> None:
    with pytest.raises(ValueError):
        Compiler.transform(Const("not a number"), int)


def test_transform_reports_dynamic_error_during_render() -> None:
    transformed = Compiler.transform(lambda frame: frame.data["value"], int)
    assert transformed(Frame(data={"value": "4"})) == 4
    with pytest.raises(ValueError):
        transformed(Frame(data={"value": "not a number"}))
