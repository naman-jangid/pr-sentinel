from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.risk_engine.explain import build_summary
from app.risk_engine.normalize import normalize
from app.risk_engine.policy import DEFAULT_POLICY_PATH, Policy, load_policy
from app.risk_engine.score import CAP_SECRETS, ScoringInput, assess, display_score, noisy_or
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

POLICY = load_policy()
ALL_SCANNERS = [
    ScannerName.SEMGREP, ScannerName.GITLEAKS, ScannerName.OSV_SCANNER,
    ScannerName.GUARDDOG, ScannerName.REGISTRY_METADATA,
]  # fmt: skip


def secret(path: str = "app/settings.py", **kw: object) -> Finding:
    values: dict[str, object] = {
        "fingerprint": f"fp-{path}-{kw.get('line_start', 6)}",
        "provenance": Provenance.SCANNER,
        "sources": [ScannerName.GITLEAKS],
        "rule_id": "aws-access-token",
        "category": Category.SECRET,
        "severity": Severity.CRITICAL,
        "confidence": Confidence.HIGH,
        "title": "Secret committed",
        "description": "test",
        "file_path": path,
        "line_start": 6,
        "introduced": Introduced.INTRODUCED,
        "evidence": [
            EvidenceRef(kind="scanner_output", source=ScannerName.GITLEAKS, detail="test")
        ],
    }
    values.update(kw)
    return Finding.model_validate(values)


def runs(*, skipped: tuple[ScannerName, ...] = ()) -> list[ScannerRun]:
    return [
        ScannerRun(
            scanner=s,
            status=ScannerStatus.SKIPPED if s in skipped else ScannerStatus.SUCCEEDED,
            reason="Not implemented yet" if s in skipped else None,
        )
        for s in ALL_SCANNERS
    ]


def run_assess(findings: list[Finding], scanner_runs: list[ScannerRun]):  # type: ignore[no-untyped-def]
    return assess(
        ScoringInput(
            findings=normalize(findings), scanner_runs=scanner_runs, capabilities={CAP_SECRETS}
        ),
        POLICY,
    )


def test_default_policy_is_valid_and_hash_is_stable() -> None:
    assert POLICY.weights.vulnerability_severity == 0.25
    assert POLICY.content_hash() == load_policy().content_hash()
    assert POLICY.content_hash().startswith("sha256:")


def test_policy_rejects_bad_weights_and_ai_block(tmp_path: Path) -> None:
    data = yaml.safe_load(DEFAULT_POLICY_PATH.read_text())
    data["weights"]["secret_exposure"] = 0.5
    with pytest.raises(ValidationError, match=r"sum to 1\.0"):
        Policy.model_validate(data)
    data = yaml.safe_load(DEFAULT_POLICY_PATH.read_text())
    data["ai"]["max_escalation"] = "BLOCK"
    with pytest.raises(ValidationError, match="never escalate"):
        Policy.model_validate(data)


def test_noisy_or_and_display_score() -> None:
    assert noisy_or([]) == 0
    assert noisy_or([1.0]) == 100
    assert noisy_or([0.5, 0.5]) == pytest.approx(75)
    assert noisy_or([2.0, -1.0]) == 100  # clamped
    assert (display_score(11.6), display_score(47.5), display_score(0)) == (10, 50, 0)


def test_introduced_secret_blocks() -> None:
    a = run_assess([secret()], runs())
    assert a.final_verdict == Verdict.BLOCK
    assert [t.rule_id for t in a.triggers] == ["secret.introduced"]
    assert a.triggers[0].finding_ids == ["F1"]
    secret_dim = next(d for d in a.dimensions if d.key == "secret_exposure")
    assert secret_dim.score == 100 and secret_dim.contribution == 10
    assert a.band == Verdict.LOW_RISK  # the gate, not the score, decides


def test_secret_in_test_path_is_a_floor_not_a_gate() -> None:
    a = run_assess([secret("tests/test_settings.py", confidence=Confidence.LOW)], runs())
    assert a.final_verdict == Verdict.REVIEW_REQUIRED
    assert [t.rule_id for t in a.triggers] == ["secret.low_confidence"]


def test_dismissed_or_preexisting_secret_does_not_gate() -> None:
    fp = secret(review_status=ReviewStatus.FALSE_POSITIVE)
    pre = secret("app/other.py", introduced=Introduced.PRE_EXISTING)
    a = run_assess([fp, pre], runs())
    assert a.final_verdict == Verdict.LOW_RISK
    assert a.triggers == []


def test_clean_pr_with_full_coverage_is_low_risk() -> None:  # risk model §12, scenario C
    a = run_assess([], runs())
    assert (a.score, a.final_verdict, a.coverage.level) == (0, Verdict.LOW_RISK, "high")


def test_skipped_applicable_scanner_prevents_low_risk() -> None:
    a = run_assess([], runs(skipped=(ScannerName.SEMGREP,)))
    assert a.final_verdict == Verdict.REVIEW_REQUIRED
    assert a.triggers[-1].rule_id == "coverage.incomplete"
    assert "Semgrep" in a.triggers[-1].explanation


def test_not_applicable_scanner_does_not_reduce_coverage() -> None:
    scanner_runs = runs()
    scanner_runs[2] = ScannerRun(
        scanner=ScannerName.OSV_SCANNER, status=ScannerStatus.SKIPPED, applicable=False
    )
    assert run_assess([], scanner_runs).final_verdict == Verdict.LOW_RISK


def test_ai_hypotheses_never_score_or_gate() -> None:
    hypo = secret(provenance=Provenance.AI_HYPOTHESIS, sources=[ScannerName.LLM])
    assert run_assess([hypo], runs()).final_verdict == Verdict.LOW_RISK


def test_normalize_dedupes_and_assigns_ordered_ids() -> None:
    low = secret("b.py", severity=Severity.LOW, confidence=Confidence.LOW, fingerprint="x")
    crit = secret("a.py")
    dup = secret("a.py", sources=[ScannerName.SEMGREP], fingerprint="y")
    out = normalize([low, crit, dup])
    assert [(f.display_id, f.file_path) for f in out] == [("F1", "a.py"), ("F2", "b.py")]
    assert out[0].sources == [ScannerName.GITLEAKS, ScannerName.SEMGREP]
    assert len(out[0].evidence) == 2


def test_template_summary_names_verdict_and_action() -> None:
    a = run_assess([secret()], runs())
    summary = build_summary(a, normalize([secret()]), None)
    assert summary.deterministic.startswith("Verdict: Block.")
    assert "rotate" in summary.recommended_actions[0].text
    assert summary.recommended_actions[0].finding_ids == ["F1"]


def test_heuristic_and_scanner_on_same_line_stay_separate() -> None:
    from app.risk_engine.normalize import normalize
    from app.schemas.enums import (
        Category,
        Confidence,
        Introduced,
        Provenance,
        ScannerName,
        Severity,
    )
    from app.schemas.findings import EvidenceRef, Finding

    def mk(prov: Provenance, source: ScannerName, rule: str) -> Finding:
        return Finding(
            fingerprint=rule, provenance=prov, sources=[source], rule_id=rule,
            category=Category.CI_CD, severity=Severity.MEDIUM, confidence=Confidence.MEDIUM,
            title=rule, description="t", file_path=".github/workflows/ci.yml", line_start=9,
            introduced=Introduced.INTRODUCED,
            evidence=[EvidenceRef(kind="heuristic", source=source, detail="t")],
        )  # fmt: skip

    out = normalize([mk(Provenance.SCANNER, ScannerName.SEMGREP, "mutable-tag"),
                     mk(Provenance.HEURISTIC, ScannerName.SENTINEL_RULES, "ci.unpinned_action")])  # fmt: skip
    assert sorted(f.rule_id or "" for f in out) == ["ci.unpinned_action", "mutable-tag"]


def test_untested_migration_counts_as_sensitive_untested() -> None:
    """Decision 2026-12-14: floor F4 also covers migrations (migration-drop-column fixture)."""
    from app.risk_engine.correlate import repo_findings
    from app.schemas.repo import BlastRadius, SensitiveCategory, SensitiveFile

    path = "migrations/versions/0042_drop_legacy_email.py"
    br = BlastRadius(
        untested_changes=[path],
        sensitive_files=[SensitiveFile(path=path, categories=["migrations"], weight=0.5)],
    )
    categories = [SensitiveCategory(name="migrations", weight=0.5, paths=["**/migrations/**"])]
    rules = {f.rule_id for f in repo_findings(br, categories)}
    assert "test_gap.untested_sensitive" in rules
    assert "test_gap.untested_changes" not in rules
