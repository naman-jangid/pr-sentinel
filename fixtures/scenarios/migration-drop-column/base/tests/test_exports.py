from app.exports import export_row
from app.models import Customer


def test_export_row():
    row = export_row(Customer(email="a@example.invalid", legacy_email=None))
    assert row["legacy_email"] == ""
