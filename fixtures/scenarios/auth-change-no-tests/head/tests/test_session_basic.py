from app.auth.session import is_expired


def test_not_expired_when_fresh() -> None:
    assert is_expired(issued_at=1000.0, now=1100.0) is False
