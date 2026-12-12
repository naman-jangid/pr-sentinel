from app.db import connect
from app.search import find_customers


def search_handler(request_args: dict[str, str]) -> list[tuple]:
    """Handle GET /customers?name=... using the raw query parameter."""
    return find_customers(connect(), request_args.get("name", ""))
