import sqlite3


def find_customers(conn: sqlite3.Connection, name: str) -> list[tuple]:
    cur = conn.cursor()
    cur.execute(f"SELECT id, name, email FROM customers WHERE name = '{name}'")
    return cur.fetchall()
