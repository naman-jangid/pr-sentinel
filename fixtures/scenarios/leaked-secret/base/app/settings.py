"""Runtime settings for the report exporter."""

import os

EXPORT_BUCKET = os.environ.get("EXPORT_BUCKET", "reports-dev")
AWS_REGION = os.environ.get("AWS_REGION", "eu-west-1")
