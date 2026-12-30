import pytest

from textcompose import render
from textcompose.nodes import Cell, Row, Table
from textcompose.targets import Plain, TelegramHTML, TelegramMarkdownV2


@pytest.mark.parametrize(
    ("target", "opening", "closing"),
    [(Plain, "", ""), (TelegramHTML, "<pre>", "</pre>"), (TelegramMarkdownV2, "```\n", "\n```")],
)
def test_short_header_is_padded_when_data_has_more_columns(target, opening, closing) -> None:
    table = Table(Row(Cell("a", header=True)), Row(Cell("b"), Cell("c")))

    result = render(table, target=target)

    assert result == opening + "| a   |     |\n| --- | --- |\n| b   | c   |" + closing
