import sqlite3


def connect(path: str = "customers.db") -> sqlite3.Connection:
    return sqlite3.connect(path)
