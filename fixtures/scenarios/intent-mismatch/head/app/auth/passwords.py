import hmac


def check_password(stored_hash: str, candidate: str) -> bool:
    return hmac.compare_digest(stored_hash, candidate)
