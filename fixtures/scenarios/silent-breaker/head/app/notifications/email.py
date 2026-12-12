"""Order notification emails."""

from app.shared.customers import find_customer
from app.shared.models import Order


def build_confirmation(order: Order) -> str:
    customer = find_customer(order.customer_id)
    to = customer.email if customer else "unknown"
    return f"To: {to}\nYour order {order.order_id} totals {order.total}."
