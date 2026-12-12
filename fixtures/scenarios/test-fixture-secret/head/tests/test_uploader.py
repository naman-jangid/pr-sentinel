import json
from pathlib import Path

from app.uploader import build_client_config


def test_config_from_sample_credentials() -> None:
    sample = json.loads((Path(__file__).parent / "fixtures" / "sample_credentials.json").read_text())
    cfg = build_client_config(sample["access_key_id"], sample["secret_access_key"])
    assert cfg["access_key_id"] == sample["access_key_id"]
