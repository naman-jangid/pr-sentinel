import pytest

from app.auth.login import login


def test_unknown_user():
    with pytest.raises(LookupError):
        login("nobody@example.invalid", "x")
