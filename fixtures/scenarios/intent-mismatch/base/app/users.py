from dataclasses import dataclass


@dataclass
class User:
    email: str
    password_hash: str
    is_active: bool


def find_user(email: str) -> User | None:
    return None
