"""Builds object keys and upload configuration for exported reports."""

from datetime import date

from app import settings


def object_key(report_name: str, day: date) -> str:
    return f"{settings.EXPORT_BUCKET}/{day.isoformat()}/{report_name}.csv"


def upload_config() -> dict[str, str]:
    return {
        "region": settings.AWS_REGION,
        "access_key_id": settings.AWS_ACCESS_KEY_ID,
        "secret_access_key": settings.AWS_SECRET_ACCESS_KEY,
    }
