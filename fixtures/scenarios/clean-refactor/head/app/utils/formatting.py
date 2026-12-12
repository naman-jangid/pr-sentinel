"""Text formatting helpers."""

ELLIPSIS = "..."


def _group_digits(digits: str, separator: str = ",") -> str:
    """Insert a thousands separator into a string of digits."""
    groups: list[str] = []
    while len(digits) > 3:
        groups.insert(0, digits[-3:])
        digits = digits[:-3]
    groups.insert(0, digits)
    return separator.join(groups)


def _sign(negative: bool) -> str:
    return "-" if negative else ""


def _fill(text: str, width: int) -> int:
    """Number of padding characters needed to reach `width` (never negative)."""
    return max(width - len(text), 0)


def format_currency(amount: float, symbol: str = "$") -> str:
    whole, frac = divmod(round(abs(amount) * 100), 100)
    return f"{_sign(amount < 0)}{symbol}{_group_digits(str(whole))}.{frac:02d}"


def format_percent(ratio: float, places: int = 1) -> str:
    value = round(ratio * 100, places)
    return f"{value:.{places}f}%"


def format_count(count: int) -> str:
    return _sign(count < 0) + _group_digits(str(abs(count)))


def format_compact(count: int) -> str:
    """Short human form such as 1.2K or 3.4M."""
    magnitude = abs(count)
    for limit, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if magnitude >= limit:
            return f"{_sign(count < 0)}{magnitude / limit:.1f}{suffix}"
    return str(count)


def format_bytes(size: int) -> str:
    """Binary size with one decimal, e.g. 1.5 KiB."""
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if abs(value) < 1024 or unit == "GiB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GiB"


def format_duration(seconds: int) -> str:
    """Compact duration such as 1h 05m 09s."""
    hours, rest = divmod(max(seconds, 0), 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def truncate(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    if width <= len(ELLIPSIS):
        return text[:width]
    return text[: width - len(ELLIPSIS)] + ELLIPSIS


def pad_left(text: str, width: int) -> str:
    return " " * _fill(text, width) + text


def pad_right(text: str, width: int) -> str:
    return text + " " * _fill(text, width)


def center(text: str, width: int) -> str:
    total = _fill(text, width)
    left = total // 2
    return " " * left + text + " " * (total - left)


def format_table_row(cells: list[str], widths: list[int]) -> str:
    parts = [pad_right(truncate(cell, width), width) for cell, width in zip(cells, widths, strict=False)]
    return " | ".join(parts)


def format_table_header(titles: list[str], widths: list[int]) -> str:
    row = format_table_row(titles, widths)
    rule = "-+-".join("-" * width for width in widths)
    return f"{row}\n{rule}"


def format_key_value(pairs: dict[str, str], key_width: int = 12) -> str:
    """One `key: value` line per pair with aligned keys."""
    return "\n".join(f"{pad_right(key, key_width)}: {value}" for key, value in pairs.items())
