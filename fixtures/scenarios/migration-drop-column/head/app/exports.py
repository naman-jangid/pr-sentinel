from app.models import Customer


def export_row(customer: Customer) -> dict[str, str]:
    # Older integrations still read the legacy address.
    return {"email": customer.email, "legacy_email": customer.legacy_email or ""}
