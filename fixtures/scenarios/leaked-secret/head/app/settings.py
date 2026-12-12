"""Runtime settings for the report exporter."""

import os

EXPORT_BUCKET = os.environ.get("EXPORT_BUCKET", "reports-dev")
AWS_REGION = os.environ.get("AWS_REGION", "eu-west-1")

# Credentials for the nightly export job.
# TODO: move these to the secret manager before the next release.
AWS_ACCESS_KEY_ID = "__PRS_SYNTHETIC_AWS_ACCESS_KEY_ID__"
AWS_SECRET_ACCESS_KEY = "__PRS_SYNTHETIC_AWS_SECRET_ACCESS_KEY__"
