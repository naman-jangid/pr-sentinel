from app.billing.invoice import amount_due, render_invoice
from app.shared.models import Order


def make_order() -> Order:
    return Order(order_id=7, customer_id=1, total=20.0, paid=5.0)


def test_render_invoice_mentions_order() -> None:
    assert "order 7" in render_invoice(make_order())


def test_amount_due_is_positive() -> None:
    assert amount_due(make_order()) > 0
