"""Customer lookups (in-memory stand-in for a database)."""

from dataclasses import dataclass


@dataclass
class Customer:
    customer_id: int
    email: str


_CUSTOMERS = {1: Customer(1, "ada@example.test"), 2: Customer(2, "grace@example.test")}


def find_customer(customer_id: int) -> Customer | None:
    return _CUSTOMERS.get(customer_id)
