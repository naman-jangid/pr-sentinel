"""docs/risk-model.md section 12: the worked examples must be reproduced exactly."""

from __future__ import annotations

import pytest

from app.risk_engine.normalize import normalize
from app.risk_engine.policy import load_policy
from app.risk_engine.score import (
    CAP_BLAST_RADIUS,
    CAP_CICD,
    CAP_DEPENDENCY_VULNS,
    CAP_REACHABILITY,
    CAP_SAST,
    CAP_SECRETS,
    CAP_SUPPLY_CHAIN,
    ScoringInput,
    assess,
)
from app.schemas.enums import (
    Category,
    Confidence,
    Introduced,
    Provenance,
    ReviewStatus,
    ScannerName,
    ScannerStatus,
    Severity,
    Verdict,
)
from app.schemas.findings import EvidenceRef, Finding, ScannerRun
from app.schemas.repo import BlastRadius, StaleDependent

POLICY = load_policy()
ALL_CAPS = {
    CAP_SECRETS, CAP_SAST, CAP_DEPENDENCY_VULNS, CAP_SUPPLY_CHAIN, CAP_REACHABILITY,
    CAP_BLAST_RADIUS, CAP_CICD,
}  # fmt: skip
RUNS = [
    ScannerRun(scanner=s, status=ScannerStatus.SUCCEEDED)
    for s in (ScannerName.SEMGREP, ScannerName.GITLEAKS, ScannerName.OSV_SCANNER,
              ScannerName.GUARDDOG, ScannerName.REGISTRY_METADATA)
]  # fmt: skip


def heuristic(rule_id: str, category: Category, weight: float, **kw: object) -> Finding:
    values: dict[str, object] = {
        "fingerprint": f"{rule_id}-{kw.get('package_name', kw.get('file_path', ''))}",
        "provenance": Provenance.HEURISTIC,
        "sources": [ScannerName.SENTINEL_RULES],
        "rule_id": rule_id,
        "category": category,
        "severity": Severity.MEDIUM,
        "confidence": Confidence.MEDIUM,
        "title": rule_id,
        "description": "test",
        "introduced": Introduced.INTRODUCED,
        "evidence": [EvidenceRef(kind="heuristic", source=ScannerName.SENTINEL_RULES, detail="t")],
        "signal_weight": weight,
    }
    values.update(kw)
    return Finding.model_validate(values)


def signal(rule_id: str, weight: float) -> Finding:
    return heuristic(
        rule_id, Category.SUPPLY_CHAIN_SIGNAL, weight, package_name="quickfmt-currency",
        package_ecosystem="npm", file_path="package.json", reach=1.0,
    )  # fmt: skip


def scenario_a() -> list[Finding]:
    return [
        signal("install_script_network", 0.35),
        signal("obfuscation", 0.35),
        signal("env_read_and_network_send", 0.50),
        signal("new_package_7d", 0.15),
        signal("single_maintainer_no_repo", 0.10),
        heuristic("sensitive.payments", Category.SENSITIVE_CHANGE, 0.6,
                  file_path="src/billing/invoice.ts"),
        heuristic("test_gap.untested_sensitive", Category.TEST_GAP, 0.40,
                  file_path="src/billing/invoiceFormat.ts"),
    ]  # fmt: skip


def scenario_b() -> tuple[list[Finding], BlastRadius]:
    dependents = ["app/billing/invoice.py", "app/reports/revenue.py", "app/notifications/email.py"]
    stale = heuristic(
        "interface.stale_dependents", Category.INTERFACE_CHANGE, 0.7,
        file_path="app/shared/models.py",
        evidence=[EvidenceRef(kind="stale_dependent", source=ScannerName.SENTINEL_RULES,
                              file_path=p, detail="t") for p in dependents],
    )  # fmt: skip
    gap = heuristic("test_gap.untested_changes", Category.TEST_GAP, 0.25,
                    file_path="app/orders/create.py")  # fmt: skip
    br = BlastRadius(
        stale_dependents=[
            StaleDependent(path=p, imports_from="app/shared/models.py", symbols=["Order.total"],
                           lines=[1], sensitive_categories=["payments"] if "billing" in p else [])
            for p in dependents
        ]
    )  # fmt: skip
    return [stale, gap], br


def run(findings: list[Finding], br: BlastRadius | None = None):  # type: ignore[no-untyped-def]
    return assess(
        ScoringInput(findings=normalize(findings), scanner_runs=RUNS, capabilities=ALL_CAPS,
                     blast_radius=br),
        POLICY,
    )  # fmt: skip


def dims(assessment):  # type: ignore[no-untyped-def]
    return {d.key: d.score for d in assessment.dimensions}


def test_scenario_a_trojan_horse() -> None:
    a = run(scenario_a())
    assert a.packages[0].package_risk == pytest.approx(0.8384, abs=1e-4)  # "0.84"
    d = dims(a)
    assert d["dependency_reputation"] == pytest.approx(83.84, abs=0.01)
    assert d["exploitability"] == pytest.approx(83.84, abs=0.01)
    assert d["code_change"] == pytest.approx(76.0)
    assert a.score == pytest.approx(44.94, abs=0.01)  # risk model: 45.0 using D2=D3=84
    assert a.display_score == 45
    assert a.band == Verdict.REVIEW_REQUIRED
    rules = {t.rule_id: t.verdict for t in a.triggers}
    assert rules["supply_chain.corroborated"] == Verdict.HIGH_RISK
    assert rules["sensitive.untested"] == Verdict.REVIEW_REQUIRED
    assert a.final_verdict == Verdict.HIGH_RISK


def test_scenario_b_silent_breaker() -> None:
    findings, br = scenario_b()
    a = run(findings, br)
    assert dims(a)["code_change"] == pytest.approx(77.5)
    assert a.score == pytest.approx(11.62, abs=0.01)  # 0.15 x 77.5 = 11.6
    assert a.band == Verdict.LOW_RISK  # breadth alone would miss it
    assert {t.rule_id: t.verdict for t in a.triggers} == {
        "interface.stale_dependents": Verdict.HIGH_RISK
    }
    assert a.final_verdict == Verdict.HIGH_RISK


def test_scenario_c_clean_pr() -> None:
    a = run([])
    assert (a.score, a.band, a.final_verdict, a.coverage.level) == (
        0, Verdict.LOW_RISK, Verdict.LOW_RISK, "high"
    )  # fmt: skip
    assert all(d.computed for d in a.dimensions)


def test_single_signal_category_is_capped() -> None:
    a = run([signal("install_script", 0.15), signal("install_script_network", 0.35)])
    assert a.packages[0].package_risk == 0.30  # one category is never enough
    assert {t.rule_id for t in a.triggers} == {"supply_chain.suspicious"}
    assert a.final_verdict == Verdict.REVIEW_REQUIRED


def test_metadata_only_signals_are_capped() -> None:
    a = run([signal("new_package_7d", 0.15), signal("typosquatting", 0.30),
             heuristic("maintainers_changed", Category.SUPPLY_CHAIN_SIGNAL, 0.20,
                       package_name="quickfmt-currency", package_ecosystem="npm")])  # fmt: skip
    assert a.packages[0].package_risk <= 0.35


def test_dismissing_signals_removes_supply_chain_floor() -> None:
    findings = [
        f.model_copy(update={"review_status": ReviewStatus.FALSE_POSITIVE})
        if f.category == Category.SUPPLY_CHAIN_SIGNAL else f
        for f in scenario_a()
    ]  # fmt: skip
    a = run(findings)
    assert "supply_chain.corroborated" not in {t.rule_id for t in a.triggers}
    assert a.final_verdict == Verdict.REVIEW_REQUIRED  # F4 still applies


def test_stale_dependents_below_threshold_is_review_required() -> None:
    stale = heuristic(
        "interface.stale_dependents", Category.INTERFACE_CHANGE, 0.5, file_path="app/a.py",
        evidence=[EvidenceRef(kind="stale_dependent", source=ScannerName.SENTINEL_RULES,
                              file_path="app/b.py", detail="t")],
    )  # fmt: skip
    a = run([stale], BlastRadius())
    assert {t.rule_id: t.verdict for t in a.triggers} == {
        "interface.stale_dependents": Verdict.REVIEW_REQUIRED
    }


def test_critical_reachable_vulnerability_blocks() -> None:
    vuln = Finding(
        fingerprint="v", provenance=Provenance.SCANNER, sources=[ScannerName.OSV_SCANNER],
        rule_id="GHSA-xxxx", category=Category.DEPENDENCY_VULNERABILITY,
        severity=Severity.CRITICAL, confidence=Confidence.HIGH, title="t", description="t",
        package_name="lib", package_ecosystem="npm", package_version="1.0.0",
        vulnerability_id="GHSA-xxxx", introduced=Introduced.INTRODUCED, reach=0.6,
        evidence=[EvidenceRef(kind="scanner_output", source=ScannerName.OSV_SCANNER, detail="t")],
    )  # fmt: skip
    a = run([vuln])
    assert a.final_verdict == Verdict.BLOCK
    assert [t.rule_id for t in a.triggers] == ["vulnerability.critical_reachable"]
    unused = run([vuln.model_copy(update={"reach": 0.25})])
    assert unused.final_verdict == Verdict.HIGH_RISK  # F3 critical, not gated


def test_ci_dangerous_trigger_floor() -> None:
    prt = heuristic("ci.pull_request_target_checkout", Category.CI_CD, 0.525,
                    file_path=".github/workflows/ci.yml")  # fmt: skip
    a = run([prt])
    assert a.final_verdict == Verdict.HIGH_RISK
    assert "ci.dangerous_trigger" in {t.rule_id for t in a.triggers}


def test_preexisting_backlog_counts_as_one_item() -> None:
    def vuln(i: int) -> Finding:
        return Finding(
            fingerprint=f"v{i}",
            provenance=Provenance.SCANNER,
            sources=[ScannerName.OSV_SCANNER],
            rule_id=f"GHSA-{i}",
            category=Category.DEPENDENCY_VULNERABILITY,
            severity=Severity.HIGH,
            confidence=Confidence.HIGH,
            title="t",
            description="t",
            package_name=f"lib{i}",
            package_ecosystem="npm",
            package_version="1.0.0",
            vulnerability_id=f"GHSA-{i}",
            introduced=Introduced.PRE_EXISTING,
            reach=0.25,
            evidence=[
                EvidenceRef(kind="scanner_output", source=ScannerName.OSV_SCANNER, detail="t")
            ],
        )

    one = run([vuln(0)])
    many = run([vuln(i) for i in range(50)])
    assert dims(many)["vulnerability_severity"] == dims(one)["vulnerability_severity"] == 14.0
    assert many.final_verdict == Verdict.LOW_RISK and many.triggers == []
