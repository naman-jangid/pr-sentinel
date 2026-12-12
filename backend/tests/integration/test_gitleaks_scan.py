"""Real Gitleaks binary against the leaked-secret fixture (runs in the backend container)."""

import uuid
from pathlib import Path

import pytest

from app.ingestion.fixture import load_scenario, materialize_fixture
from app.ingestion.workspace import create_workspace, finalize_workspace, remove_workspace
from app.scanners import gitleaks
from app.schemas.enums import ScannerStatus, Severity
from tests.conftest import make_settings

pytestmark = pytest.mark.scanners
REPO_FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "scenarios"


async def test_gitleaks_finds_synthetic_aws_key_redacted(tmp_path: Path) -> None:
    settings = make_settings(workspace_root=tmp_path / "ws", fixtures_root=REPO_FIXTURES)
    scenario = load_scenario(REPO_FIXTURES, "leaked-secret")
    dirs = create_workspace(settings, uuid.uuid4())
    try:
        await materialize_fixture(REPO_FIXTURES, scenario, dirs)
        workspace, _diff = await finalize_workspace(dirs, settings)
        run, findings = await gitleaks.scan(workspace, "pinned")
        assert run.status == ScannerStatus.SUCCEEDED, run.reason
        aws = [f for f in findings if f.rule_id == "aws-access-token"]
        assert aws and aws[0].file_path == "app/settings.py"
        assert aws[0].severity == Severity.CRITICAL
        key_value = next(
            ln
            for ln in (workspace.repo_dir / "app/settings.py").read_text().splitlines()
            if ln.startswith("AWS_ACCESS_KEY_ID")
        ).split('"')[1]
        for f in findings:
            assert key_value not in f.model_dump_json(), "secret must be redacted"
    finally:
        remove_workspace(dirs.root)
