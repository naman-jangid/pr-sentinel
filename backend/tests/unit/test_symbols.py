from app.analysis.symbols import diff_symbols, extract_js_symbols, extract_python_symbols


def _by_name(changes):  # type: ignore[no-untyped-def]
    return {c.name: c for c in changes}


def test_python_symbols_functions_classes_fields_methods() -> None:
    text = """
from dataclasses import dataclass

CONSTANT = 1
_hidden = 2

def public(a: int, b: str = "x") -> bool: ...
def _private(): ...
async def fetch(url): ...

@dataclass
class Order:
    order_id: int
    total: float = 0.0
    def pay(self, amount: float) -> None: ...
    def _internal(self): ...

class _Hidden:
    value: int
"""
    table = extract_python_symbols(text)
    assert table is not None
    assert set(table) == {
        "CONSTANT",
        "public",
        "fetch",
        "Order",
        "Order.order_id",
        "Order.total",
        "Order.pay",
    }
    assert table["Order.total"] == ("field", "float")
    assert table["public"][1] == "def public(a: int, b: str='x') -> bool"
    assert table["fetch"][1].startswith("async def fetch")


def test_python_field_rename_is_removed_plus_added() -> None:
    base = "class Order:\n    total: float\n"
    head = "class Order:\n    total_amount: float\n"
    changes = _by_name(diff_symbols("m.py", base, head))
    assert changes["Order.total"].change == "removed"
    assert changes["Order.total"].kind == "field"
    assert changes["Order.total_amount"].change == "added"
    assert "Order" not in changes


def test_python_signature_change_and_init() -> None:
    base = "def f(a): ...\nclass C:\n    def __init__(self, a): ...\n    def m(self): ...\n"
    head = "def f(a, b): ...\nclass C:\n    def __init__(self, a, b): ...\n    def m(self): ...\n"
    changes = _by_name(diff_symbols("m.py", base, head))
    assert changes["f"].change == "signature_changed"
    assert changes["C"].change == "signature_changed"
    assert "C.m" not in changes
    assert "C.__init__" not in changes


def test_python_unparseable_yields_no_symbols() -> None:
    assert extract_python_symbols("def (:") is None
    assert diff_symbols("m.py", "def (:", "def f(): ...") == []


def test_removed_file_reports_all_symbols_removed() -> None:
    changes = diff_symbols("m.py", "def f(): ...\n", None)
    assert [(c.name, c.change) for c in changes] == [("f", "removed")]


def test_js_exported_names_only() -> None:
    text = """
export function build(a, b) { return a; }
export const VALUE = 3;
export default class Widget {}
export interface Props { x: number }
function internal() {}
export { internal as visible, other };
"""
    table = extract_js_symbols(text)
    assert set(table) == {"build", "VALUE", "Widget", "Props", "visible", "other"}
    assert table["build"][0] == "function"
    assert table["Widget"][0] == "class"
    changes = diff_symbols("a.ts", text, text.replace("(a, b)", "(a)"))
    assert [(c.name, c.change) for c in changes] == [("build", "signature_changed")]
