SESSION_TTL_SECONDS = 3600


def is_expired(issued_at: float, now: float) -> bool:
    return now - issued_at > SESSION_TTL_SECONDS


def can_refresh(issued_at: float, now: float, revoked: bool) -> bool:
    return not revoked and not is_expired(issued_at, now)
