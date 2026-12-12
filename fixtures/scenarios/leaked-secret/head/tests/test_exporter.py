from datetime import date

from app.exporter import object_key


def test_object_key_contains_date() -> None:
    assert "2026-01-31" in object_key("revenue", date(2026, 1, 31))
