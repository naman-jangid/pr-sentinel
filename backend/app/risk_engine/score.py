"""Deterministic risk scoring (docs/risk-model.md §7-§10). Pure: no I/O."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field

from app.ingestion.classify import is_test_path
from app.risk_engine.policy import Policy
from app.schemas.assessment import (
    Coverage,
    DimensionKey,
    DimensionScore,
    RiskAssessment,
    RuleTrigger,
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
from app.schemas.findings import Finding, ScannerRun

# Capabilities: what the analysis actually examined. A dimension is "computed" only when the
# capabilities it depends on were analysed.
CAP_SECRETS = "secrets"
CAP_SAST = "sast"
CAP_DEPENDENCY_VULNS = "dependency_vulnerabilities"
CAP_SUPPLY_CHAIN = "supply_chain"
CAP_REACHABILITY = "reachability"
CAP_BLAST_RADIUS = "blast_radius"
CAP_CICD = "cicd"

SEVERITY_VALUE = {
    Severity.CRITICAL: 1.0,
    Severity.HIGH: 0.7,
    Severity.MEDIUM: 0.4,
    Severity.LOW: 0.15,
    Severity.INFO: 0.0,
}
CONFIDENCE_VALUE = {Confidence.HIGH: 1.0, Confidence.MEDIUM: 0.75, Confidence.LOW: 0.5}
_SEVERITY_RANK = [Severity.INFO, Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]
_CONFIDENCE_RANK = [Confidence.LOW, Confidence.MEDIUM, Confidence.HIGH]

SCANNER_LABELS = {
    ScannerName.SEMGREP: "Semgrep (SAST)",
    ScannerName.GITLEAKS: "Gitleaks (secrets)",
    ScannerName.OSV_SCANNER: "OSV-Scanner (known vulnerabilities)",
    ScannerName.GUARDDOG: "GuardDog (package behaviour)",
    ScannerName.REGISTRY_METADATA: "Package registry metadata",
    ScannerName.SENTINEL_RULES: "PR Sentinel heuristics",
    ScannerName.LLM: "AI reasoning",
}

_DIMENSIONS: list[tuple[DimensionKey, str, frozenset[str]]] = [
    (
        "vulnerability_severity",
        "Vulnerability severity",
        frozenset({CAP_SAST, CAP_DEPENDENCY_VULNS}),
    ),
    ("exploitability", "Exploitability / reachability", frozenset({CAP_REACHABILITY})),
    ("dependency_reputation", "Dependency reputation", frozenset({CAP_SUPPLY_CHAIN})),
    ("code_change", "Code change risk", frozenset({CAP_BLAST_RADIUS})),
    ("secret_exposure", "Secret exposure", frozenset({CAP_SECRETS})),
    ("cicd_config", "CI/CD and configuration", frozenset({CAP_CICD})),
]


@dataclass
class ScoringInput:
    findings: list[Finding]
    scanner_runs: list[ScannerRun]
    capabilities: set[str] = field(default_factory=set)
    not_analysed: list[str] = field(default_factory=list)  # non-scanner gaps, user-facing


def noisy_or(values: Iterable[float]) -> float:
    """100 * (1 - prod(1 - v)), values clamped to [0, 1]."""
    product = math.prod(1.0 - min(1.0, max(0.0, v)) for v in values)
    return 100.0 * (1.0 - product)


def _intro_factor(finding: Finding, policy: Policy) -> float:
    if finding.introduced == Introduced.INTRODUCED:
        return 1.0
    if finding.introduced == Introduced.PRE_EXISTING:
        return policy.factors.preexisting
    return 0.5


def _base_value(finding: Finding, policy: Policy) -> float:
    return (
        SEVERITY_VALUE[finding.severity]
        * CONFIDENCE_VALUE[finding.confidence]
        * _intro_factor(finding, policy)
    )


def _is_example_path(path: str | None) -> bool:
    if path is None:
        return False
    lowered = path.lower()
    return is_test_path(path) or any(
        seg in lowered.split("/")[:-1] for seg in ("fixtures", "fixture", "examples", "example")
    )


def _items(key: DimensionKey, findings: list[Finding], policy: Policy) -> list[tuple[float, str]]:
    items: list[tuple[float, str]] = []
    for f in findings:
        if key == "vulnerability_severity" and f.category in (
            Category.SAST,
            Category.DEPENDENCY_VULNERABILITY,
        ):
            items.append((_base_value(f, policy), f.display_id))
        elif key == "secret_exposure" and f.category == Category.SECRET:
            location = policy.factors.test_path_secret if _is_example_path(f.file_path) else 1.0
            items.append((_base_value(f, policy) * location, f.display_id))
        elif key == "cicd_config" and f.category in (
            Category.CI_CD,
            Category.CONFIGURATION,
            Category.SCANNER_TAMPERING,
        ):
            items.append((_base_value(f, policy), f.display_id))
        # exploitability, dependency_reputation and code_change items depend on reachability,
        # package-signal and blast-radius analysis (implemented in later tasks, see TODO.md).
    return items


def _scorable(findings: list[Finding]) -> list[Finding]:
    """Findings that count toward the score: not dismissed, not AI hypotheses."""
    return [
        f
        for f in findings
        if f.review_status != ReviewStatus.FALSE_POSITIVE
        and f.provenance != Provenance.AI_HYPOTHESIS
    ]


def _gating(findings: list[Finding]) -> list[Finding]:
    """Findings eligible for gates/floors: introduced, not dismissed or accepted, not AI."""
    return [
        f
        for f in _scorable(findings)
        if f.introduced == Introduced.INTRODUCED and f.review_status != ReviewStatus.ACCEPTED_RISK
    ]


def band_for(score: float, policy: Policy) -> Verdict:
    if score >= policy.bands.high_risk:
        return Verdict.HIGH_RISK
    if score >= policy.bands.review_required:
        return Verdict.REVIEW_REQUIRED
    return Verdict.LOW_RISK


def _at_least(severity: Severity, minimum: Severity) -> bool:
    return _SEVERITY_RANK.index(severity) >= _SEVERITY_RANK.index(minimum)


def _conf_at_least(confidence: Confidence, minimum: Confidence) -> bool:
    return _CONFIDENCE_RANK.index(confidence) >= _CONFIDENCE_RANK.index(minimum)


def _where(f: Finding) -> str:
    if f.file_path:
        return f"{f.file_path}:{f.line_start}" if f.line_start else f.file_path
    return f.package_name or "the PR"


def _rules(findings: list[Finding], policy: Policy) -> list[RuleTrigger]:
    triggers: list[RuleTrigger] = []
    eligible = _gating(findings)
    secrets = [f for f in eligible if f.category == Category.SECRET]

    gated_secrets = [
        f
        for f in secrets
        if _at_least(f.severity, Severity.HIGH)
        and _conf_at_least(f.confidence, Confidence.MEDIUM)
        and not _is_example_path(f.file_path)
    ]
    if policy.gates.secret_introduced and gated_secrets:
        triggers.append(
            RuleTrigger(
                rule_id="secret.introduced",
                kind="gate",
                verdict=Verdict.BLOCK,
                explanation=(
                    "A credential was committed in this PR "
                    f"({', '.join(_where(f) for f in gated_secrets)}). "
                    "Policy blocks merging until it is removed from the branch history and rotated."
                ),
                finding_ids=[f.display_id for f in gated_secrets],
            )
        )
    malicious = [
        f
        for f in eligible
        if (f.vulnerability_id or "").startswith("MAL-")
        or any(a.startswith("MAL-") for a in f.vulnerability_aliases)
    ]
    if policy.gates.known_malicious and malicious:
        triggers.append(
            RuleTrigger(
                rule_id="dependency.known_malicious",
                kind="gate",
                verdict=Verdict.BLOCK,
                explanation=(
                    "A dependency added or changed by this PR has a known-malicious (MAL-) "
                    "advisory in OSV."
                ),
                finding_ids=[f.display_id for f in malicious],
            )
        )

    weak_secrets = [f for f in secrets if f not in gated_secrets]
    if policy.floors.secret_low_confidence and weak_secrets:
        triggers.append(
            RuleTrigger(
                rule_id="secret.low_confidence",
                kind="floor",
                verdict=Verdict.REVIEW_REQUIRED,
                explanation=(
                    "Possible secrets were detected in test/example paths or with low confidence; "
                    "a reviewer should confirm they are not real credentials."
                ),
                finding_ids=[f.display_id for f in weak_secrets],
            )
        )

    if policy.floors.high_finding:
        non_secret = [f for f in eligible if f.category != Category.SECRET and f not in malicious]
        critical = [f for f in non_secret if f.severity == Severity.CRITICAL]
        high = [
            f
            for f in non_secret
            if f.severity == Severity.HIGH and _conf_at_least(f.confidence, Confidence.MEDIUM)
        ]
        if critical:
            triggers.append(
                RuleTrigger(
                    rule_id="finding.critical_introduced",
                    kind="floor",
                    verdict=Verdict.HIGH_RISK,
                    explanation="This PR introduces critical-severity findings.",
                    finding_ids=[f.display_id for f in critical],
                )
            )
        if high:
            triggers.append(
                RuleTrigger(
                    rule_id="finding.high_introduced",
                    kind="floor",
                    verdict=Verdict.REVIEW_REQUIRED,
                    explanation=(
                        "This PR introduces high-severity findings that need engineering review."
                    ),
                    finding_ids=[f.display_id for f in high],
                )
            )
    return triggers


def compute_coverage(data: ScoringInput) -> tuple[Coverage, bool]:
    """Returns coverage and whether an applicable scanner did not succeed."""
    analysed: list[str] = []
    gaps: list[str] = []
    scanner_gap = False
    for run in data.scanner_runs:
        label = SCANNER_LABELS.get(run.scanner, run.scanner.value)
        if run.status == ScannerStatus.SUCCEEDED:
            version = f" {run.tool_version}" if run.tool_version else ""
            analysed.append(f"{label}{version}")
        elif run.applicable:
            scanner_gap = True
            gaps.append(f"{label}: {run.reason or run.status.value}")
    gaps.extend(data.not_analysed)
    secrets_gap = any(
        r.scanner == ScannerName.GITLEAKS and r.status != ScannerStatus.SUCCEEDED
        for r in data.scanner_runs
    )
    if not gaps:
        level = "high"
    elif len(gaps) == 1 and not secrets_gap:
        level = "medium"
    else:
        level = "low"
    return Coverage(level=level, analysed=analysed, not_analysed=gaps), scanner_gap


def display_score(score: float) -> int:
    return int(5 * round(score / 5))


def assess(data: ScoringInput, policy: Policy) -> RiskAssessment:
    scorable = _scorable(data.findings)
    weights = policy.weights.model_dump()
    dimensions: list[DimensionScore] = []
    for key, label, required in _DIMENSIONS:
        computed = bool(required & data.capabilities)
        items = _items(key, scorable, policy) if computed else []
        value = noisy_or(v for v, _ in items)
        weight = float(weights[key])
        dimensions.append(
            DimensionScore(
                key=key,
                label=label,
                weight=weight,
                score=round(value, 2),
                contribution=round(weight * value, 2),
                driver_finding_ids=[fid for v, fid in items if v > 0],
                computed=computed,
            )
        )
    score = round(sum(d.contribution for d in dimensions), 2)
    band = band_for(score, policy)

    triggers = _rules(data.findings, policy)
    coverage, scanner_gap = compute_coverage(data)
    if scanner_gap or coverage.level == "low":
        triggers.append(
            RuleTrigger(
                rule_id="coverage.incomplete",
                kind="coverage",
                verdict=Verdict.REVIEW_REQUIRED,
                explanation="Analysis incomplete: " + "; ".join(coverage.not_analysed) + ".",
            )
        )

    verdict = max([band, *(t.verdict for t in triggers)], key=lambda v: v.rank)
    return RiskAssessment(
        score=score,
        display_score=display_score(score),
        band=band,
        dimensions=dimensions,
        triggers=triggers,
        coverage=coverage,
        deterministic_verdict=verdict,
        final_verdict=verdict,
    )
