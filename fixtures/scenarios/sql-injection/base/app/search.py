import sqlite3


def find_customers(conn: sqlite3.Connection, name: str) -> list[tuple]:
    cur = conn.cursor()
    cur.execute("SELECT id, name, email FROM customers WHERE name = ?", (name,))
    return cur.fetchall()
