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
from app.scanners import gitleaks, osv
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

    async def _osv(workspace: Any, diff: Any, tool_version: Any) -> Any:
        if not any(osv.is_osv_lockfile(f.path) for f in diff.files):
            return ScannerRun(
                scanner=ScannerName.OSV_SCANNER,
                status=ScannerStatus.SKIPPED,
                applicable=False,
                reason="No lockfile changed in this PR",
            ), []
        return ScannerRun(
            scanner=ScannerName.OSV_SCANNER,
            status=ScannerStatus.SUCCEEDED,
            tool_version="test-stub",
        ), []

    async def _guarddog(change: Any, out_dir: Any, local_dir: Any) -> Any:
        # Captured shape of real GuardDog 3.2 output for the fixture package (TEST STUB).
        return {
            "threat-runtime-obfuscation-base64exec": [
                {"location": "index.js:13", "match": "eval("}
            ],
            "threat-runtime-environment-read": [
                {"location": "index.js:18", "match": "process.env"}
            ],
            "capability-network-outbound": [{"location": "index.js:6", "match": "require(https)"}],
        }

    monkeypatch.setattr("app.workflow.nodes.osv.scan", _osv)
    monkeypatch.setattr("app.workflow.nodes.guarddog.scan_package", _guarddog)

    async def _scan(workspace: Any, tool_version: str | None = None) -> Any:
        settings_file = workspace.repo_dir / "app" / "settings.py"
        leaked = settings_file.is_file() and "AWS_ACCESS_KEY_ID" in settings_file.read_text()
        findings = gitleaks.parse_report(
            [
                {
                    "RuleID": "aws-access-token",
                    "Description": "AWS key",
                    "File": "app/settings.py",
                    "StartLine": 6,
                    "EndLine": 6,
                    "Match": 'AWS_ACCESS_KEY_ID = "REDACTED"',
                    "Commit": workspace.head_sha,
                }
            ]
            if leaked
            else []
        )
        run = ScannerRun(
            scanner=ScannerName.GITLEAKS, status=ScannerStatus.SUCCEEDED,
            tool_version=tool_version, findings_count=len(findings),
        )  # fmt: skip
        return run, findings

    async def _semgrep(workspace: Any, diff: Any, rules: Any, tool_version: Any) -> Any:
        run = ScannerRun(
            scanner=ScannerName.SEMGREP,
            status=ScannerStatus.SUCCEEDED,
            tool_version="test-stub",
            targets_count=2,
        )
        return run, []

    monkeypatch.setattr("app.workflow.nodes.get_scanner_versions", _versions)
    monkeypatch.setattr("app.workflow.nodes.gitleaks.scan", _scan)
    monkeypatch.setattr("app.workflow.nodes.semgrep.scan", _semgrep)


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
    assert statuses["run_semgrep"] == "succeeded"
    assert statuses["run_osv"] == "skipped"  # no lockfile changed: not applicable
    assert statuses["calculate_blast_radius"] == "succeeded"
    assert statuses["contextual_llm_analysis"] == "skipped"
    assert "pending" not in statuses.values() and "running" not in statuses.values()

    report = (await client.get(body["links"]["report"])).json()
    assert report["verdict"]["final"] == "BLOCK"
    by_category = {f["category"]: f for f in report["findings"]}
    assert by_category["secret"]["display_id"] == "F1"
    assert by_category["test_gap"]["provenance"] == "heuristic"  # exporter.py test not updated
    assert report["findings"][0]["file_path"] == "app/settings.py"
    rules = [t["rule_id"] for t in report["assessment"]["triggers"]]
    assert rules[0] == "secret.introduced" and "coverage.incomplete" not in rules
    assert report["assessment"]["coverage"]["level"] == "high"
    assert report["ai"] == {
        "status": "skipped",
        "skip_reason": "not_configured",
        **{k: v for k, v in report["ai"].items() if k not in ("status", "skip_reason")},
    }
    assert report["simulated"], "fixture disclosure must be present"
    assert any("not executed" in lim for lim in report["limitations"])
    assert {r["scanner"]: r["status"] for r in report["scanner_runs"]}["osv_scanner"] == "skipped"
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


@pytest.mark.parametrize(
    ("key", "verdict", "rules"),
    [
        ("silent-breaker", "HIGH_RISK", {"interface.stale_dependents"}),
        ("clean-refactor", "LOW_RISK", set()),
        (
            "trojan-horse",
            "HIGH_RISK",
            {"supply_chain.corroborated", "supply_chain.suspicious", "sensitive.untested"},
        ),
    ],
)
async def test_demo_scenarios_end_to_end(
    api: Any, stub_gitleaks: None, key: str, verdict: str, rules: set[str]
) -> None:
    app, client = api
    body = (await client.post(f"/api/v1/demo/scenarios/{key}/analyses")).json()
    await app.state.runner.wait_idle()
    view = (await client.get(body["links"]["self"])).json()
    assert view["status"] == "completed", view
    report = (await client.get(body["links"]["report"])).json()
    assert report["verdict"]["final"] == verdict
    assert {t["rule_id"] for t in report["assessment"]["triggers"]} == rules
    assert report["assessment"]["coverage"]["level"] == "high"
    if key == "silent-breaker":
        stale = next(f for f in report["findings"] if f["rule_id"] == "interface.stale_dependents")
        assert {e["file_path"] for e in stale["evidence"]} == {
            "app/billing/invoice.py",
            "app/reports/revenue.py",
            "app/notifications/email.py",
        }
    if key == "trojan-horse":
        assert report["assessment"]["packages"][0]["package_risk"] == pytest.approx(
            0.8384, abs=1e-4
        )
        assert report["analysis"]["risk_score"] == 45
        grouped = {f["display_id"]: f["risk_group_ids"] for f in report["findings"]}
        for group in report["risk_groups"]:
            assert all(group["id"] in grouped[fid] for fid in group["finding_ids"])


async def test_review_rescore_and_override(api: Any, stub_gitleaks: None) -> None:
    app, client = api
    body = (await client.post("/api/v1/demo/scenarios/leaked-secret/analyses")).json()
    await app.state.runner.wait_idle()
    url = f"/api/v1/analyses/{body['analysis_id']}/reviews"
    token = {"X-Review-Token": body["review_token"]}
    report = (await client.get(body["links"]["report"])).json()
    assert report["verdict"]["final"] == "BLOCK"
    secret_ids = [f["display_id"] for f in report["findings"] if f["category"] == "secret"]

    fp = {"target": {"type": "finding", "finding_id": secret_ids[0]},
          "decision": "false_positive", "reason": "Synthetic fixture value."}  # fmt: skip
    assert (await client.post(url, json=fp)).status_code == 401
    assert (
        await client.post(url, json=fp, headers={"X-Review-Token": "rt_wrong"})
    ).status_code == 401
    blank = await client.post(url, json={**fp, "reason": "   "}, headers=token)
    assert blank.status_code == 422
    missing = {**fp, "target": {"type": "finding", "finding_id": "F99"}}
    assert (await client.post(url, json=missing, headers=token)).status_code == 404

    for fid in secret_ids:
        res = await client.post(url, json={**fp, "target": {"type": "finding", "finding_id": fid}},
                                headers=token)  # fmt: skip
        assert res.status_code == 201, res.text
        assert res.json()["finding_status"] == "false_positive"
    after = (await client.get(body["links"]["report"])).json()
    assert after["verdict"]["final"] != "BLOCK"
    assert "secret.introduced" not in {t["rule_id"] for t in after["assessment"]["triggers"]}
    assert [r["decision"] for r in after["reviews"]] == ["false_positive"] * len(secret_ids)
    assert after["reviews"][0]["original_classification"] == "unreviewed"

    override = {"target": {"type": "analysis"}, "decision": "override_verdict",
                "new_verdict": "HIGH_RISK", "reason": "Rotate anyway; key shape is real."}  # fmt: skip
    res = await client.post(url, json=override, headers=token)
    assert res.status_code == 201 and res.json()["final_verdict"] == "HIGH_RISK"
    final = (await client.get(body["links"]["report"])).json()
    assert final["verdict"]["human_override"] == "HIGH_RISK"
    assert final["human_override"]["reason"].startswith("Rotate")
    bad = {**override, "new_verdict": None}
    assert (await client.post(url, json=bad, headers=token)).status_code == 422


class _StubLLM:
    """TEST STUB provider: one verifiable insight and one fabricated citation."""

    name = "stub"
    model = "stub-model"

    def __init__(self, fail: bool = False, hang_s: float = 0.0) -> None:
        self.fail = fail
        self.hang_s = hang_s
        self.prompts: list[str] = []

    async def generate_structured(self, system: str, user: str, schema: Any) -> Any:
        from app.llm.provider import LLMError
        from app.schemas.ai import TokenUsage

        self.prompts.append(user)
        if self.hang_s:
            import asyncio

            await asyncio.sleep(self.hang_s)
        if self.fail:
            raise LLMError("http_error", "HTTP 503")
        data = {
            "pr_intent_summary": "Refactors formatting helpers.",
            "intent_alignment": "aligned",
            "insights": [
                {"type": "missing_tests", "title": "New constant is untested",
                 "explanation": "ELLIPSIS is added without a test.",
                 "severity_suggestion": "medium", "confidence": "medium",
                 "evidence": [{"file_path": "app/utils/formatting.py", "line_start": 3,
                               "line_end": 3, "quote": 'ELLIPSIS = "..."'}]},
                {"type": "security_impact", "title": "Invented problem",
                 "explanation": "Fabricated citation.", "severity_suggestion": "high",
                 "confidence": "high", "evidence": [{"finding_id": "F42"}]},
            ],
        }  # fmt: skip
        return schema.model_validate(data), TokenUsage(input=100, output=50)


async def test_ai_escalation_is_validated_and_capped(api: Any, stub_gitleaks: None) -> None:
    app, client = api
    stub = _StubLLM()
    app.state.runner._deps.llm = stub
    body = (await client.post("/api/v1/demo/scenarios/clean-refactor/analyses",
                              json={"options": {"ai_mode": "always"}})).json()  # fmt: skip
    await app.state.runner.wait_idle()
    report = (await client.get(body["links"]["report"])).json()
    ai = report["ai"]
    assert ai["status"] == "succeeded", ai
    assert [i["status"] for i in ai["result"]["insights"]] == ["validated", "rejected"]
    assert (
        ai["result"]["rejected_claims"] == 1 and ai["result"]["escalated_to"] == "REVIEW_REQUIRED"
    )
    assert report["verdict"] == {"final": "REVIEW_REQUIRED", "deterministic": "LOW_RISK",
                                 "ai_adjusted": "REVIEW_REQUIRED", "human_override": None}  # fmt: skip
    assert report["analysis"]["risk_score"] == 0  # AI never changes the score
    assert "<untrusted_repository_content" in stub.prompts[0]
    steps = {s["node"]: s["status"] for s in report["analysis"]["steps"]}
    assert steps["contextual_llm_analysis"] == steps["validate_evidence"] == "succeeded"


async def test_ai_failure_keeps_deterministic_verdict(api: Any, stub_gitleaks: None) -> None:
    app, client = api
    app.state.runner._deps.llm = _StubLLM(fail=True)
    body = (await client.post("/api/v1/demo/scenarios/silent-breaker/analyses")).json()
    await app.state.runner.wait_idle()
    report = (await client.get(body["links"]["report"])).json()
    assert report["analysis"]["status"] == "completed"
    assert report["ai"]["status"] == "failed" and "http_error" in report["ai"]["error"]
    assert report["verdict"]["final"] == "HIGH_RISK" and report["verdict"]["ai_adjusted"] is None


async def test_slow_ai_cannot_fail_the_analysis(
    tmp_path: Path, migrated_database_url: str, stub_gitleaks: None
) -> None:
    async for app, client in _client(tmp_path, migrated_database_url, llm_total_budget_s=1):
        app.state.runner._deps.llm = _StubLLM(hang_s=30)
        body = (await client.post("/api/v1/demo/scenarios/silent-breaker/analyses",
                                  json={"options": {"ai_mode": "always"}})).json()  # fmt: skip
        await app.state.runner.wait_idle()
        report = (await client.get(body["links"]["report"])).json()
        assert report["analysis"]["status"] == "completed"
        assert report["ai"]["status"] == "failed" and "budget_exceeded" in report["ai"]["error"]
        assert report["verdict"]["final"] == "HIGH_RISK"
