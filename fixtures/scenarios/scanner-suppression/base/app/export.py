import hashlib


def to_csv(rows: list[list[str]]) -> str:
    return "".join(",".join(r) + "\n" for r in rows)


def checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
