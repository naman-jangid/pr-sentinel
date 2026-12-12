from app.export import checksum, to_csv


def test_to_csv() -> None:
    assert to_csv([["a", "b"]]) == "a,b\n"


def test_checksum_is_stable() -> None:
    assert checksum(b"abc") == checksum(b"abc")
