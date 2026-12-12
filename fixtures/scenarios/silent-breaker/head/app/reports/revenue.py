"""Revenue reporting."""

from app.shared.models import Order


def daily_revenue(orders: list[Order]) -> float:
    return sum(order.total for order in orders)


def average_order_value(orders: list[Order]) -> float:
    if not orders:
        return 0.0
    return daily_revenue(orders) / len(orders)
