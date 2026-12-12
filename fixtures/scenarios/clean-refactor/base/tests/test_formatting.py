from app.utils.formatting import (
    format_count,
    format_currency,
    format_percent,
    format_table_row,
    pad_left,
    pad_right,
    truncate,
)


def test_format_currency_groups_thousands() -> None:
    assert format_currency(1234567.891) == "$1,234,567.89"


def test_format_currency_negative() -> None:
    assert format_currency(-5) == "-$5.00"


def test_format_percent() -> None:
    assert format_percent(0.256) == "25.6%"


def test_format_count() -> None:
    assert format_count(-1200) == "-1,200"


def test_truncate_adds_ellipsis() -> None:
    assert truncate("abcdefghij", 6) == "abc..."


def test_padding() -> None:
    assert pad_left("ab", 4) == "  ab"
    assert pad_right("ab", 4) == "ab  "


def test_table_row() -> None:
    assert format_table_row(["a", "bbbbbb"], [3, 4]) == "a   | b..."
