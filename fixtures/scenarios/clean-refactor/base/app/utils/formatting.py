"""Text formatting helpers."""


def format_currency(amount: float, symbol: str = "$") -> str:
    sign = "-" if amount < 0 else ""
    whole, frac = divmod(round(abs(amount) * 100), 100)
    digits = str(whole)
    groups = []
    while len(digits) > 3:
        groups.insert(0, digits[-3:])
        digits = digits[:-3]
    groups.insert(0, digits)
    return f"{sign}{symbol}{','.join(groups)}.{frac:02d}"


def format_percent(ratio: float, places: int = 1) -> str:
    value = round(ratio * 100, places)
    return f"{value:.{places}f}%"


def format_count(count: int) -> str:
    sign = "-" if count < 0 else ""
    digits = str(abs(count))
    groups = []
    while len(digits) > 3:
        groups.insert(0, digits[-3:])
        digits = digits[:-3]
    groups.insert(0, digits)
    return sign + ",".join(groups)


def truncate(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    if width <= 3:
        return text[:width]
    return text[: width - 3] + "..."


def pad_left(text: str, width: int) -> str:
    if len(text) >= width:
        return text
    return " " * (width - len(text)) + text


def pad_right(text: str, width: int) -> str:
    if len(text) >= width:
        return text
    return text + " " * (width - len(text))


def format_table_row(cells: list[str], widths: list[int]) -> str:
    parts = []
    for cell, width in zip(cells, widths, strict=False):
        parts.append(pad_right(truncate(cell, width), width))
    return " | ".join(parts)
