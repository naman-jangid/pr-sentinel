from app.utils.formatting import (
    center,
    format_bytes,
    format_compact,
    format_duration,
    format_key_value,
    format_count,
    format_currency,
    format_percent,
    format_table_header,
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


def test_format_compact() -> None:
    assert format_compact(1500) == "1.5K"
    assert format_compact(-2_500_000) == "-2.5M"
    assert format_compact(12) == "12"


def test_truncate_adds_ellipsis() -> None:
    assert truncate("abcdefghij", 6) == "abc..."


def test_padding() -> None:
    assert pad_left("ab", 4) == "  ab"
    assert pad_right("ab", 4) == "ab  "
    assert pad_left("abcdef", 4) == "abcdef"


def test_center() -> None:
    assert center("ab", 5) == " ab  "


def test_table_row() -> None:
    assert format_table_row(["a", "bbbbbb"], [3, 4]) == "a   | b..."


def test_table_header() -> None:
    assert format_table_header(["id", "name"], [3, 5]) == "id  | name \n----+------"


def test_format_bytes() -> None:
    assert format_bytes(512) == "512 B"
    assert format_bytes(1536) == "1.5 KiB"


def test_format_duration() -> None:
    assert format_duration(5) == "5s"
    assert format_duration(125) == "2m 05s"
    assert format_duration(3909) == "1h 05m 09s"


def test_format_key_value() -> None:
    assert format_key_value({"a": "1"}, key_width=3) == "a  : 1"
