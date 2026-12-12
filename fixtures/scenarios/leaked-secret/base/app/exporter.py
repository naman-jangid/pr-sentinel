"""Builds object keys for exported reports."""

from datetime import date

from app import settings


def object_key(report_name: str, day: date) -> str:
    return f"{settings.EXPORT_BUCKET}/{day.isoformat()}/{report_name}.csv"
