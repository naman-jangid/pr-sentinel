"""Pure metric computation over evaluation records (no I/O)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from app.schemas.enums import Verdict

MODES = ("scanner_only", "deterministic", "llm")
SCANNER_SOURCES = {"semgrep", "gitleaks", "osv_scanner", "guarddog"}
_SEVERITY_VERDICT = {
    "critical": Verdict.BLOCK,
    "high": Verdict.HIGH_RISK,
    "medium": Verdict.REVIEW_REQUIRED,
}


@dataclass
class Label:
    key: str
    expected_verdict: Verdict
    acceptable_verdicts: list[Verdict]
    expected_rules: list[str] = field(default_factory=list)
    expected_finding_rules: list[str] = field(default_factory=list)
    must_not_rules: list[str] = field(default_factory=list)
    category: str = ""

    @classmethod
    def from_json(cls, key: str, data: dict[str, Any]) -> Label:
        expected = Verdict(data["expected_verdict"])
        return cls(
            key=key,
            expected_verdict=expected,
            acceptable_verdicts=sorted(
                {expected, *(Verdict(v) for v in data.get("acceptable_verdicts", []))},
                key=lambda v: v.rank,
            ),
            expected_rules=list(data.get("expected_rules", [])),
            expected_finding_rules=list(data.get("expected_finding_rules", [])),
            must_not_rules=list(data.get("must_not_rules", [])),
            category=str(data.get("category", "")),
        )

    @property
    def positive(self) -> bool:
        """Needs human attention: the labelled verdict is above LOW_RISK."""
        return self.expected_verdict != Verdict.LOW_RISK


@dataclass
class Outcome:
    key: str
    mode: str
    verdict: Verdict | None  # None = the run failed
    triggers: list[str] = field(default_factory=list)
    finding_rules: list[str] = field(default_factory=list)
    latency_s: float | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    ai: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


def scanner_only_verdict(findings: list[dict[str, Any]]) -> tuple[Verdict, list[str]]:
    """Baseline: a conventional diff-aware scanner gate over the same raw scanner output.

    Introduced, scanner-sourced findings only; no correlation, context, gates or floors:
    critical -> BLOCK, high -> HIGH_RISK, medium -> REVIEW_REQUIRED, otherwise LOW_RISK.
    """
    picked = [
        f
        for f in findings
        if f.get("introduced") == "introduced"
        and (f.get("provenance") == "scanner" or SCANNER_SOURCES & set(f.get("sources", [])))
    ]
    verdict = Verdict.LOW_RISK
    for f in picked:
        candidate = _SEVERITY_VERDICT.get(str(f.get("severity")), Verdict.LOW_RISK)
        if candidate.rank > verdict.rank:
            verdict = candidate
    return verdict, sorted({str(f.get("rule_id")) for f in picked if f.get("rule_id")})


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(pct / 100 * len(ordered)) - 1)
    return ordered[index]


def _ratio(num: int, den: int) -> float | None:
    return round(num / den, 3) if den else None


def _ai_counts(done: list[Outcome], mode: str) -> dict[str, int | None]:
    if mode != "llm":
        return {"ai_succeeded": None, "ai_failed": None, "ai_validated": None, "ai_rejected": None}
    return {
        "ai_succeeded": sum(o.ai.get("status") == "succeeded" for o in done),
        "ai_failed": sum(o.ai.get("status") == "failed" for o in done),
        "ai_validated": sum(o.ai.get("validated") or 0 for o in done),
        "ai_rejected": sum(o.ai.get("rejected") or 0 for o in done),
    }


def summarize(labels: dict[str, Label], outcomes: list[Outcome], mode: str) -> dict[str, Any]:
    rows = [o for o in outcomes if o.mode == mode]
    done = [o for o in rows if o.verdict is not None]
    tp = fp = tn = fn = exact = acceptable = within_one = 0
    rule_hits = rule_total = finding_hits = finding_total = violations = 0
    for o in done:
        label = labels[o.key]
        assert o.verdict is not None
        predicted = o.verdict != Verdict.LOW_RISK
        tp += predicted and label.positive
        fp += predicted and not label.positive
        tn += not predicted and not label.positive
        fn += not predicted and label.positive
        exact += o.verdict == label.expected_verdict
        acceptable += o.verdict in label.acceptable_verdicts
        within_one += abs(o.verdict.rank - label.expected_verdict.rank) <= 1
        if mode != "scanner_only":  # the baseline has no triggers
            rule_total += len(label.expected_rules)
            rule_hits += sum(r in o.triggers for r in label.expected_rules)
            violations += sum(r in o.triggers for r in label.must_not_rules)
        finding_total += len(label.expected_finding_rules)
        finding_hits += sum(r in o.finding_rules for r in label.expected_finding_rules)
    latencies = [o.latency_s for o in done if o.latency_s is not None]
    p50, p95 = percentile(latencies, 50), percentile(latencies, 95)
    return {
        "mode": mode,
        "cases": len(rows),
        "completed": len(done),
        "failed": len(rows) - len(done),
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "precision": _ratio(tp, tp + fp),
        "recall": _ratio(tp, tp + fn),
        "false_positive_rate": _ratio(fp, fp + tn),
        "verdict_exact": _ratio(exact, len(done)),
        "verdict_acceptable": _ratio(acceptable, len(done)),
        "verdict_within_one": _ratio(within_one, len(done)),
        "trigger_recall": _ratio(rule_hits, rule_total),
        "finding_rule_recall": _ratio(finding_hits, finding_total),
        "must_not_violations": violations if mode != "scanner_only" else None,
        "latency_p50_s": round(p50, 1) if p50 is not None else None,
        "latency_p95_s": round(p95, 1) if p95 is not None else None,
        # LLM mode only: how many AI calls actually returned (a failed call leaves the deterministic
        # verdict, so without this the llm column could look like AI results when it is not).
        **_ai_counts(done, mode),
        "tokens_in": sum(o.tokens_in or 0 for o in done) or None,
        "tokens_out": sum(o.tokens_out or 0 for o in done) or None,
    }
