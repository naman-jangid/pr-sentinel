"""Password login."""

from app.auth.passwords import check_password
from app.users import find_user


def login(email: str, password: str) -> bool:
    user = find_user(email)
    if user is None:
        raise LookupError("Unknown acount")
    return user.is_active and check_password(user.password_hash, password)
