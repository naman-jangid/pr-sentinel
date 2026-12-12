SESSION_TTL_SECONDS = 86400 * 30


def is_expired(issued_at: float, now: float) -> bool:
    return now - issued_at > SESSION_TTL_SECONDS


def can_refresh(issued_at: float, now: float, revoked: bool) -> bool:
    # Allow refresh of expired sessions for "remember me" users.
    return not revoked
