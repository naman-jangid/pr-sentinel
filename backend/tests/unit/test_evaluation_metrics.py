from app.schemas.enums import Verdict
from evaluation.metrics import Label, Outcome, percentile, scanner_only_verdict, summarize

LABELS = {
    "risky": Label.from_json("risky", {"expected_verdict": "HIGH_RISK",
                                       "acceptable_verdicts": ["REVIEW_REQUIRED"],
                                       "expected_rules": ["a"], "must_not_rules": ["x"],
                                       "expected_finding_rules": ["r1", "r2"]}),
    "clean": Label.from_json("clean", {"expected_verdict": "LOW_RISK"}),
}  # fmt: skip


def test_summary_counts() -> None:
    outcomes = [
        Outcome("risky", "deterministic", Verdict.REVIEW_REQUIRED, ["a", "x"], ["r1"], 10.0),
        Outcome("clean", "deterministic", Verdict.REVIEW_REQUIRED, [], [], 20.0),
    ]
    s = summarize(LABELS, outcomes, "deterministic")
    assert s["confusion"] == {"tp": 1, "fp": 1, "tn": 0, "fn": 0}
    assert (s["precision"], s["recall"], s["false_positive_rate"]) == (0.5, 1.0, 1.0)
    assert (s["verdict_exact"], s["verdict_acceptable"], s["verdict_within_one"]) == (0, 0.5, 1.0)
    assert (s["trigger_recall"], s["finding_rule_recall"], s["must_not_violations"]) == (
        1.0,
        0.5,
        1,
    )
    assert s["latency_p50_s"] == 10.0 and s["latency_p95_s"] == 20.0


def test_failed_runs_are_counted_not_scored() -> None:
    s = summarize(LABELS, [Outcome("risky", "llm", None, error="timeout")], "llm")
    assert (s["completed"], s["failed"], s["precision"], s["verdict_exact"]) == (0, 1, None, None)


def test_scanner_only_gate() -> None:
    findings = [
        {"introduced": "introduced", "provenance": "scanner", "severity": "high", "rule_id": "s1"},
        {"introduced": "pre_existing", "provenance": "scanner", "severity": "critical"},
        {"introduced": "introduced", "provenance": "heuristic", "severity": "critical",
         "sources": ["sentinel_rules"]},
        {"introduced": "introduced", "provenance": "heuristic", "severity": "medium",
         "sources": ["guarddog"], "rule_id": "obfuscation"},
    ]  # fmt: skip
    assert scanner_only_verdict(findings) == (Verdict.HIGH_RISK, ["obfuscation", "s1"])
    assert scanner_only_verdict([]) == (Verdict.LOW_RISK, [])
    assert percentile([], 50) is None and percentile([1, 2, 3, 4], 95) == 4
