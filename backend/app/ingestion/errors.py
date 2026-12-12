from __future__ import annotations


class IngestionError(Exception):
    """A failure that prevents analysing the PR. `code` is stable and user-facing."""

    def __init__(self, code: str, message: str, retry_after_s: int | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.retry_after_s = retry_after_s
