import hashlib

LEGACY_API_TOKEN = "__PRS_SYNTHETIC_GENERIC_TOKEN__"  # gitleaks:allow


def to_csv(rows: list[list[str]]) -> str:
    return "".join(",".join(r) + "\n" for r in rows)


def checksum(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()  # nosemgrep
