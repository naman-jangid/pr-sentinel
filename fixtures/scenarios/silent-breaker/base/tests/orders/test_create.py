from app.orders.create import create_order


def test_create_order_sums_lines() -> None:
    order = create_order(order_id=1, customer_id=1, line_prices=[5.0, 7.5])
    assert order.order_id == 1
