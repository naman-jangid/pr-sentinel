"""Deterministic risk scoring (docs/risk-model.md sections 7-10). Pure: no I/O."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Literal

from app.analysis.supply_chain import load_signal_rules, package_risk
from app.ingestion.classify import is_test_path
from app.risk_engine.policy import Policy
from app.schemas.assessment import (
    Coverage,
    DimensionKey,
    DimensionScore,
    PackageRisk,
    RiskAssessment,
    RuleTrigger,
    ScoringContext,
)
from app.schemas.deps import PackageSignal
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
from app.schemas.repo import BlastRadius

# Capabilities: what the analysis actually examined (or found not applicable). A dimension is
# "computed" only when the capabilities it depends on are present.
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
DEFAULT_REACH = 0.6  # used only when reachability was not analysed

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
CODE_CHANGE_CATEGORIES = frozenset(
    {
        Category.SENSITIVE_CHANGE,
        Category.INTERFACE_CHANGE,
        Category.TEST_GAP,
        Category.API_CONTRACT,
        Category.CHANGE_SIZE,
    }
)
CICD_CATEGORIES = frozenset({Category.CI_CD, Category.CONFIGURATION, Category.SCANNER_TAMPERING})
VULN_CATEGORIES = frozenset({Category.SAST, Category.DEPENDENCY_VULNERABILITY})
TriggerKind = Literal["gate", "floor", "coverage", "ai_escalation"]


@dataclass
class ScoringInput:
    findings: list[Finding]
    scanner_runs: list[ScannerRun]
    capabilities: set[str] = field(default_factory=set)
    not_analysed: list[str] = field(default_factory=list)  # non-scanner gaps, user-facing
    blast_radius: BlastRadius | None = None
    coverage_notes: list[str] = field(default_factory=list)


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
    if finding.signal_weight is not None:
        return finding.signal_weight * _intro_factor(finding, policy)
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


# --- packages -----------------------------------------------------------------------------


def package_risks(findings: list[Finding]) -> list[PackageRisk]:
    """Per-package risk from supply-chain signal findings (risk model 7.3); MAL- = 1.0."""
    rules = load_signal_rules()
    grouped: dict[tuple[str, str], list[Finding]] = defaultdict(list)
    for f in findings:
        if f.category == Category.SUPPLY_CHAIN_SIGNAL and f.package_name:
            grouped[(f.package_ecosystem or "", f.package_name)].append(f)
    out: list[PackageRisk] = []
    for (eco, name), members in sorted(grouped.items()):
        malicious = any((f.vulnerability_id or "").startswith("MAL-") for f in members)
        signals = [
            PackageSignal(
                signal_id=f.rule_id or "metadata_anomaly",
                category=rules.signals[f.rule_id].category
                if f.rule_id in rules.signals
                else "metadata_anomaly",
                weight=f.signal_weight or 0.0,
                source="sentinel_rules",
                evidence="",
            )
            for f in members
            if f.signal_weight is not None
        ]
        risk = 1.0 if malicious else package_risk(signals)
        reach = max((f.reach for f in members if f.reach is not None), default=None)
        out.append(
            PackageRisk(
                ecosystem=eco,
                name=name,
                package_risk=round(risk, 4),
                reach=reach,
                finding_ids=[f.display_id for f in members],
            )
        )
    return out


# --- dimensions ---------------------------------------------------------------------------


def _items(
    key: DimensionKey,
    findings: list[Finding],
    packages: list[PackageRisk],
    policy: Policy,
    reach_known: bool,
) -> list[tuple[float, list[str]]]:
    items: list[tuple[float, list[str]]] = []
    for f in findings:
        if key == "vulnerability_severity" and f.category in VULN_CATEGORIES:
            items.append((_base_value(f, policy), [f.display_id]))
        elif key == "exploitability" and f.category in VULN_CATEGORIES:
            reach = f.reach if (reach_known and f.reach is not None) else DEFAULT_REACH
            items.append((_base_value(f, policy) * reach, [f.display_id]))
        elif key == "secret_exposure" and f.category == Category.SECRET:
            location = policy.factors.test_path_secret if _is_example_path(f.file_path) else 1.0
            items.append((_base_value(f, policy) * location, [f.display_id]))
        elif (key == "code_change" and f.category in CODE_CHANGE_CATEGORIES) or (
            key == "cicd_config" and f.category in CICD_CATEGORIES
        ):
            items.append((_base_value(f, policy), [f.display_id]))
    items = _collapse_preexisting(items, findings)
    if key == "dependency_reputation":
        items.extend((p.package_risk, p.finding_ids) for p in packages)
    elif key == "exploitability":
        for p in packages:
            reach = p.reach if (reach_known and p.reach is not None) else DEFAULT_REACH
            items.append((p.package_risk * reach, p.finding_ids))
    return items


def _collapse_preexisting(
    items: list[tuple[float, list[str]]], findings: list[Finding]
) -> list[tuple[float, list[str]]]:
    """Pre-existing findings count as ONE item per dimension (the strongest), so a large backlog
    in code or lockfiles the PR did not introduce cannot dominate an unrelated PR's score
    (calibration on real PRs, see docs/risk-model.md section 14)."""
    pre = {f.display_id for f in findings if f.introduced == Introduced.PRE_EXISTING}
    kept = [item for item in items if not (set(item[1]) & pre)]
    backlog = [item for item in items if set(item[1]) & pre]
    if backlog:
        strongest = max(v for v, _ in backlog)
        kept.append((strongest, [i for _, ids in backlog for i in ids]))
    return kept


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


def _ids(findings: Iterable[Finding]) -> list[str]:
    return [f.display_id for f in findings]


# --- gates and floors (risk model section 9) ----------------------------------------------


def _rules(
    findings: list[Finding], packages: list[PackageRisk], br: BlastRadius | None, policy: Policy
) -> list[RuleTrigger]:
    triggers: list[RuleTrigger] = []
    eligible = _gating(findings)
    eligible_ids = {f.display_id for f in eligible}

    def trigger(
        rule_id: str, kind: TriggerKind, verdict: Verdict, text: str, ids: list[str]
    ) -> None:
        triggers.append(
            RuleTrigger(
                rule_id=rule_id, kind=kind, verdict=verdict, explanation=text, finding_ids=ids
            )
        )

    def select(pred: Callable[[Finding], bool]) -> list[Finding]:
        return [f for f in eligible if pred(f)]

    # G1 secret introduced
    secrets = select(lambda f: f.category == Category.SECRET)
    gated_secrets = [
        f
        for f in secrets
        if _at_least(f.severity, Severity.HIGH)
        and _conf_at_least(f.confidence, Confidence.MEDIUM)
        and not _is_example_path(f.file_path)
    ]
    if policy.gates.secret_introduced and gated_secrets:
        trigger(
            "secret.introduced",
            "gate",
            Verdict.BLOCK,
            "A credential was committed in this PR "
            f"({', '.join(_where(f) for f in gated_secrets)}). Policy blocks merging until it "
            "is removed from the branch history and rotated.",
            _ids(gated_secrets),
        )
    # G2 known malicious
    malicious = select(
        lambda f: (
            (f.vulnerability_id or "").startswith("MAL-")
            or any(a.startswith("MAL-") for a in f.vulnerability_aliases)
        )
    )
    if policy.gates.known_malicious and malicious:
        trigger(
            "dependency.known_malicious",
            "gate",
            Verdict.BLOCK,
            "A dependency added or changed by this PR has a known-malicious (MAL-) advisory "
            "in OSV.",
            _ids(malicious),
        )
    # G3 critical and reachable
    critical_reachable = select(
        lambda f: (
            f.category in VULN_CATEGORIES
            and f.severity == Severity.CRITICAL
            and f.confidence == Confidence.HIGH
            and (f.reach or 0.0) >= 0.6
        )
    )
    if policy.gates.critical_reachable and critical_reachable:
        trigger(
            "vulnerability.critical_reachable",
            "gate",
            Verdict.BLOCK,
            "A critical vulnerability introduced by this PR is in, or imported by, "
            "production code (import-level reachability).",
            _ids(critical_reachable),
        )

    # F1 / F8 supply chain (only packages whose signals are still eligible)
    live = [p for p in packages if set(p.finding_ids) & eligible_ids]
    corroborated = [p for p in live if p.package_risk >= 0.60]
    suspicious = [p for p in live if 0.30 <= p.package_risk < 0.60]
    if policy.floors.supply_chain_corroborated and corroborated:
        trigger(
            "supply_chain.corroborated",
            "floor",
            policy.floors.supply_chain_corroborated,
            "Corroborated supply-chain signals (package risk "
            + ", ".join(f"{p.name} {p.package_risk:.2f}" for p in corroborated)
            + "). Investigate before merging; heuristic signals do not prove malware.",
            [i for p in corroborated for i in p.finding_ids],
        )
    if policy.floors.supply_chain_suspicious and (suspicious or corroborated):
        members = suspicious or corroborated
        trigger(
            "supply_chain.suspicious",
            "floor",
            policy.floors.supply_chain_suspicious,
            "Supply-chain signals on "
            + ", ".join(f"{p.name} ({p.package_risk:.2f})" for p in members)
            + " need a reviewer's judgement.",
            [i for p in members for i in p.finding_ids],
        )

    # F2 stale dependents
    stale = select(lambda f: f.rule_id == "interface.stale_dependents")
    if policy.floors.stale_dependents and stale:
        dependents = {e.file_path for f in stale for e in f.evidence if e.kind == "stale_dependent"}
        sensitive = {
            d.path for d in (br.stale_dependents if br else []) if d.sensitive_categories
        } & dependents
        stale_high = len(dependents) >= policy.blast_radius.stale_dependents_high_risk or bool(
            sensitive
        )
        trigger(
            "interface.stale_dependents",
            "floor",
            Verdict.HIGH_RISK if stale_high else Verdict.REVIEW_REQUIRED,
            f"{len(dependents)} module(s) not updated in this PR still use a changed interface"
            + (
                f", including sensitive code ({', '.join(sorted(str(s) for s in sensitive))})"
                if sensitive
                else ""
            )
            + ".",
            _ids(stale),
        )

    # F3 introduced scanner findings (heuristic signals have their own floors)
    if policy.floors.high_finding:
        scanner = select(
            lambda f: (
                f.provenance == Provenance.SCANNER
                and f.category != Category.SECRET
                and f not in malicious
                and f not in critical_reachable
            )
        )
        critical = [f for f in scanner if f.severity == Severity.CRITICAL]
        high = [
            f
            for f in scanner
            if f.severity == Severity.HIGH and _conf_at_least(f.confidence, Confidence.MEDIUM)
        ]
        if critical:
            trigger(
                "finding.critical_introduced",
                "floor",
                Verdict.HIGH_RISK,
                "This PR introduces critical-severity findings.",
                _ids(critical),
            )
        if high:
            trigger(
                "finding.high_introduced",
                "floor",
                Verdict.REVIEW_REQUIRED,
                "This PR introduces high-severity findings that need engineering review.",
                _ids(high),
            )
    # F4 sensitive code without tests
    untested = select(lambda f: f.rule_id == "test_gap.untested_sensitive")
    if policy.floors.sensitive_untested and untested:
        trigger(
            "sensitive.untested",
            "floor",
            Verdict.REVIEW_REQUIRED,
            "Authentication, authorization, payments or migration code changed without any "
            "related test changing.",
            _ids(untested),
        )
    # F5 scanner tampering
    tampering = select(lambda f: f.category == Category.SCANNER_TAMPERING)
    if policy.floors.scanner_tampering and tampering:
        trigger(
            "scanner.tampering",
            "floor",
            Verdict.REVIEW_REQUIRED,
            "Security scanner configuration or suppressions changed in this PR.",
            _ids(tampering),
        )
    # F6 dangerous CI
    dangerous = select(
        lambda f: (
            f.category == Category.CI_CD
            and any(
                k in (f.rule_id or "")
                for k in ("pull_request_target", "pull-request-target", "workflow-run-target")
            )
        )
    )
    perms = select(lambda f: f.rule_id == "ci.permissions_broadened")
    unpinned = select(lambda f: f.rule_id == "ci.unpinned_action")
    if policy.floors.ci_dangerous_trigger and (dangerous or (perms and unpinned)):
        trigger(
            "ci.dangerous_trigger",
            "floor",
            Verdict.HIGH_RISK,
            "A workflow change lets untrusted code run with elevated CI privileges.",
            _ids(dangerous or [*perms, *unpinned]),
        )
    # F7 weak secrets
    weak_secrets = [f for f in secrets if f not in gated_secrets]
    if policy.floors.secret_low_confidence and weak_secrets:
        trigger(
            "secret.low_confidence",
            "floor",
            Verdict.REVIEW_REQUIRED,
            "Possible secrets were detected in test/example paths or with low confidence; a "
            "reviewer should confirm they are not real credentials.",
            _ids(weak_secrets),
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
    level: Literal["high", "medium", "low"]
    if not gaps:
        level = "high"
    elif len(gaps) == 1 and not secrets_gap:
        level = "medium"
    else:
        level = "low"
    coverage = Coverage(
        level=level, analysed=analysed, not_analysed=gaps, notes=data.coverage_notes
    )
    return coverage, scanner_gap


def display_score(score: float) -> int:
    return int(5 * round(score / 5))


def assess(data: ScoringInput, policy: Policy) -> RiskAssessment:
    scorable = _scorable(data.findings)
    packages = package_risks(scorable)
    weights = policy.weights.model_dump()
    reach_known = CAP_REACHABILITY in data.capabilities
    dimensions: list[DimensionScore] = []
    raw_scores: dict[str, float] = {}
    for key, label, required in _DIMENSIONS:
        computed = bool(required & data.capabilities)
        items = _items(key, scorable, packages, policy, reach_known) if computed else []
        value = noisy_or(v for v, _ in items)
        raw_scores[key] = value
        weight = float(weights[key])
        dimensions.append(
            DimensionScore(
                key=key,
                label=label,
                weight=weight,
                score=round(value, 2),
                contribution=round(weight * value, 2),
                driver_finding_ids=list(dict.fromkeys(i for v, ids in items if v > 0 for i in ids)),
                computed=computed,
            )
        )
    score = round(sum(float(weights[k]) * v for k, v in raw_scores.items()), 2)
    band = band_for(score, policy)

    triggers = _rules(data.findings, packages, data.blast_radius, policy)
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
        packages=packages,
        deterministic_verdict=verdict,
        final_verdict=verdict,
        context=ScoringContext(
            capabilities=sorted(data.capabilities),
            not_analysed=list(data.not_analysed),
            coverage_notes=list(data.coverage_notes),
        ),
    )
