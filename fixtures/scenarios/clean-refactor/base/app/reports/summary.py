"""Plain-text summaries built on the formatting helpers."""

from app.utils.formatting import format_currency, format_percent, truncate


def summarize(name: str, amount: float, share: float) -> str:
    title = truncate(name, 20)
    return f"{title}: {format_currency(amount)} ({format_percent(share)})"
