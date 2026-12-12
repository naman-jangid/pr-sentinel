"""End-to-end through the API and LangGraph workflow against a real database.

Gitleaks is not installed on the host, so `gitleaks.scan` is replaced by a TEST STUB that
returns a parsed report. The real binary is exercised by tests/integration/test_gitleaks_scan.py
(scanners marker, runs in the container).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.main import create_app
from app.scanners import gitleaks
from app.schemas.enums import ScannerName, ScannerStatus
from app.schemas.findings import ScannerRun
from app.schemas.health import ScannerCheck
from tests.conftest import make_settings

pytestmark = pytest.mark.db
REPO_FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "scenarios"


@pytest.fixture
def stub_gitleaks(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _versions(refresh: bool = False) -> dict[str, ScannerCheck]:
        return {"gitleaks": ScannerCheck(status="ok", version="test-stub")}

    async def _scan(workspace: Any, tool_version: str | None = None) -> Any:
        findings = gitleaks.parse_report(
            [{"RuleID": "aws-access-token", "Description": "AWS key", "File": "app/settings.py",
              "StartLine": 6, "EndLine": 6, "Match": "AWS_ACCESS_KEY_ID = \"REDACTED\"",
              "Commit": workspace.head_sha}]
        )  # fmt: skip
        run = ScannerRun(
            scanner=ScannerName.GITLEAKS, status=ScannerStatus.SUCCEEDED,
            tool_version=tool_version, findings_count=len(findings),
        )  # fmt: skip
        return run, findings

    monkeypatch.setattr("app.workflow.nodes.get_scanner_versions", _versions)
    monkeypatch.setattr("app.workflow.nodes.gitleaks.scan", _scan)


async def _client(tmp_path: Path, db_url: str, **overrides: object) -> AsyncIterator[Any]:
    values: dict[str, object] = {
        "database_url": db_url, "workspace_root": tmp_path / "ws",
        "fixtures_root": REPO_FIXTURES, "rate_limit_per_hour": 1000,
    }  # fmt: skip
    settings = make_settings(**{**values, **overrides})
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield app, client


@pytest.fixture
async def api(tmp_path: Path, migrated_database_url: str) -> AsyncIterator[Any]:
    async for pair in _client(tmp_path, migrated_database_url):
        yield pair


async def test_leaked_secret_demo_blocks(api: Any, stub_gitleaks: None, tmp_path: Path) -> None:
    app, client = api
    scenarios = (await client.get("/api/v1/demo/scenarios")).json()
    assert "leaked-secret" in [s["key"] for s in scenarios]

    created = await client.post("/api/v1/demo/scenarios/leaked-secret/analyses")
    assert created.status_code == 202
    body = created.json()
    assert body["review_token"].startswith("rt_")
    await app.state.runner.wait_idle()

    view = (await client.get(body["links"]["self"])).json()
    assert view["status"] == "completed", view
    assert view["final_verdict"] == "BLOCK"
    assert view["is_demo"] is True and view["pr"]["url"] is None
    statuses = {s["node"]: s["status"] for s in view["steps"]}
    assert statuses["run_gitleaks"] == "succeeded"
    assert statuses["run_semgrep"] == "skipped"
    assert statuses["contextual_llm_analysis"] == "skipped"
    assert "pending" not in statuses.values() and "running" not in statuses.values()

    report = (await client.get(body["links"]["report"])).json()
    assert report["verdict"]["final"] == "BLOCK"
    assert [f["display_id"] for f in report["findings"]] == ["F1"]
    assert report["findings"][0]["file_path"] == "app/settings.py"
    rules = [t["rule_id"] for t in report["assessment"]["triggers"]]
    assert rules[0] == "secret.introduced" and "coverage.incomplete" in rules
    assert report["ai"] == {
        "status": "skipped",
        "skip_reason": "not_implemented",
        **{k: v for k, v in report["ai"].items() if k not in ("status", "skip_reason")},
    }
    assert report["simulated"], "fixture disclosure must be present"
    assert any("not executed" in lim for lim in report["limitations"])
    assert {r["scanner"]: r["status"] for r in report["scanner_runs"]}["semgrep"] == "skipped"
    assert not list((tmp_path / "ws").glob("*")), "workspace must be removed"


async def test_report_before_completion_and_unknown_ids(api: Any) -> None:
    _app, client = api
    missing = await client.get("/api/v1/analyses/00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith("application/problem+json")
    assert (await client.post("/api/v1/demo/scenarios/nope/analyses")).status_code == 404


async def test_invalid_pr_url_is_rejected(api: Any) -> None:
    _app, client = api
    for url in ("https://gitlab.com/a/b/pull/1", "https://github.com/a/b/pull/0", "x" * 400):
        resp = await client.post("/api/v1/analyses", json={"pr_url": url})
        assert resp.status_code in (400, 422), url


async def test_github_failure_is_recorded(api: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ingestion.errors import IngestionError

    async def _missing(*_a: object, **_k: object) -> None:
        raise IngestionError("pr_not_found", "Pull request not found or not public")

    monkeypatch.setattr("app.ingestion.github.GitHubClient.get_pull_request", _missing)
    app, client = api
    body = (
        await client.post("/api/v1/analyses", json={"pr_url": "https://github.com/o/r/pull/1"})
    ).json()
    await app.state.runner.wait_idle()
    view = (await client.get(body["links"]["self"])).json()
    assert view["status"] == "failed"
    assert view["error"]["code"] == "pr_not_found"
    statuses = {s["node"]: s["status"] for s in view["steps"]}
    assert statuses["ingest_pr"] == "failed" and statuses["generate_report"] == "skipped"
    assert (await client.get(body["links"]["report"])).status_code == 409


async def test_quota_limits_requests_per_ip(
    tmp_path: Path, migrated_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.analysis_runner.AnalysisRunner.submit", lambda *_: None)
    async for _app, client in _client(
        tmp_path, migrated_database_url, rate_limit_per_hour=1, ip_hash_salt="quota-test-salt"
    ):
        first = await client.post("/api/v1/demo/scenarios/leaked-secret/analyses")
        second = await client.post("/api/v1/demo/scenarios/leaked-secret/analyses")
        assert first.status_code == 202
        assert second.status_code == 429 and second.json()["code"] == "rate_limited"


async def test_active_policy_endpoint(api: Any) -> None:
    _app, client = api
    body = (await client.get("/api/v1/policies/active")).json()
    assert body["hash"].startswith("sha256:") and body["policy"]["name"] == "default"
