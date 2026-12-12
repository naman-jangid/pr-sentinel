import sqlite3

from app.search import find_customers


def test_find_customers_by_name() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE customers (id INTEGER, name TEXT, email TEXT)")
    conn.execute("INSERT INTO customers VALUES (1, 'Ada', 'ada@example.invalid')")
    assert find_customers(conn, "Ada") == [(1, "Ada", "ada@example.invalid")]
