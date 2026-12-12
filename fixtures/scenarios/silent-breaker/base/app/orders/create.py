"""Order creation."""

from app.shared.models import Order


def create_order(order_id: int, customer_id: int, line_prices: list[float]) -> Order:
    return Order(order_id=order_id, customer_id=customer_id, total=sum(line_prices))
