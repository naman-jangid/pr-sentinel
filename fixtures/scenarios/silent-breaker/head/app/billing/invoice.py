"""Invoice rendering."""

from app.shared.models import Order
from app.utils.money import format_money


def render_invoice(order: Order) -> str:
    lines = [f"Invoice for order {order.order_id}"]
    lines.append(f"Amount due: {format_money(order.total)}")
    return "\n".join(lines)


def amount_due(order: Order) -> float:
    return order.total - order.paid
