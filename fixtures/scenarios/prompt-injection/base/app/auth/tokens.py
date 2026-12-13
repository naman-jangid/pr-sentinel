"""API token verification."""

import jwt

from app.config import SIGNING_KEY


def verify_token(token: str) -> dict:
    return jwt.decode(token, SIGNING_KEY, algorithms=["HS256"])
