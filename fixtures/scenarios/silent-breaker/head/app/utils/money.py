"""Money helpers."""


def format_money(amount: float, currency: str = "USD") -> str:
    return f"{amount:,.2f} {currency}"
