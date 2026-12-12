"""Shared domain models."""

from dataclasses import dataclass


@dataclass
class Order:
    order_id: int
    customer_id: int
    total_amount: float
    paid: float = 0.0
