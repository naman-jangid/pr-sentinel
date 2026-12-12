"""Real pinned scanners on fixtures (backend container: `make test-scanners`)."""

import os
import uuid
from pathlib import Path

import pytest

from app.analysis.supply_chain import guarddog_signals, load_signal_rules
from app.core.config import Settings
from app.ingestion.fixture import load_scenario, materialize_fixture
from app.ingestion.workspace import create_workspace, finalize_workspace, remove_workspace
from app.scanners import guarddog, osv, semgrep
from app.schemas.deps import DependencyChange
from app.schemas.enums import ScannerStatus
from tests.conftest import make_settings

pytestmark = pytest.mark.scanners
REPO_FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "scenarios"
# Read at import: the autouse env-isolation fixture clears Settings variables before each test.
IMAGE_RULES_DIR = os.environ.get("SEMGREP_RULES_DIR")
NETWORK_TESTS = bool(os.environ.get("PRS_NETWORK_TESTS"))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    rules = IMAGE_RULES_DIR
    return make_settings(workspace_root=tmp_path / "ws", fixtures_root=REPO_FIXTURES,
                         semgrep_rules_dir=rules)  # fmt: skip


async def _workspace(settings: Settings, key: str):  # type: ignore[no-untyped-def]
    dirs = create_workspace(settings, uuid.uuid4())
    await materialize_fixture(REPO_FIXTURES, load_scenario(REPO_FIXTURES, key), dirs)
    workspace, diff = await finalize_workspace(dirs, settings)
    return dirs, workspace, diff


async def test_semgrep_runs_clean_on_clean_refactor(settings: Settings) -> None:
    dirs, workspace, diff = await _workspace(settings, "clean-refactor")
    try:
        run, findings = await semgrep.scan(workspace, diff, settings.semgrep_rules_dir, "pinned")
        assert run.status == ScannerStatus.SUCCEEDED, run.reason
        assert run.targets_count and findings == []
    finally:
        remove_workspace(dirs.root)


async def test_guarddog_flags_synthetic_package(tmp_path: Path) -> None:
    change = DependencyChange(ecosystem="npm", name="quickfmt-currency", new_version="1.0.3",
                              change_type="added")  # fmt: skip
    results = await guarddog.scan_package(
        change, tmp_path, REPO_FIXTURES / "trojan-horse" / "packages" / "quickfmt-currency"
    )
    ids = {s.signal_id for s in guarddog_signals(results, load_signal_rules())}
    assert {"obfuscation", "env_read_and_network_send"} <= ids


@pytest.mark.skipif(not NETWORK_TESTS, reason="OSV-Scanner needs api.osv.dev")
async def test_osv_scans_trojan_horse_lockfile(settings: Settings) -> None:
    dirs, workspace, diff = await _workspace(settings, "trojan-horse")
    try:
        run, _findings = await osv.scan(workspace, diff, "pinned")
        assert run.status == ScannerStatus.SUCCEEDED, run.reason
    finally:
        remove_workspace(dirs.root)
