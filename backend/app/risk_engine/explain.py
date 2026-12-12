"""Template-generated (non-AI) summary, recommended actions and limitations. Pure."""

from __future__ import annotations

from collections import Counter

from app.schemas.assessment import RecommendedAction, ReportSummary, RiskAssessment
from app.schemas.enums import Introduced, Provenance, Severity, Verdict
from app.schemas.findings import Finding
from app.schemas.pr import DiffSummary

VERDICT_LABELS = {
    Verdict.BLOCK: "Block",
    Verdict.HIGH_RISK: "High risk",
    Verdict.REVIEW_REQUIRED: "Review required",
    Verdict.LOW_RISK: "Low risk",
}

BASE_LIMITATIONS = [
    "Tests were not executed: PR Sentinel never runs code from analysed repositories.",
    "Findings reflect only the scanners and rules listed under Coverage; issues outside "
    "their rules are not detected.",
    "LOW RISK means no significant risk was detected in the analysis performed. It does not "
    "mean the change is secure.",
]

_ACTION_TEMPLATES = {
    "secret.introduced": (
        "Remove the committed credential, revoke and rotate it with the issuing provider, and "
        "rewrite or squash the PR branch so the value is not merged into history."
    ),
    "secret.low_confidence": (
        "Confirm the flagged values in test/example files are not real credentials; mark them "
        "as false positives in the review if they are placeholders."
    ),
    "dependency.known_malicious": (
        "Remove the dependency immediately and check whether it was installed in any CI or "
        "developer environment."
    ),
    "finding.critical_introduced": "Fix or explicitly accept each critical finding before merging.",
    "finding.high_introduced": "Have an engineer review each high-severity finding before merging.",
    "coverage.incomplete": (
        "Parts of the analysis did not run (see Coverage). Review those areas manually or re-run "
        "the analysis."
    ),
}

_SEVERITY_ORDER = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW, Severity.INFO]


def _counts(findings: list[Finding]) -> str:
    counter = Counter(f.severity for f in findings)
    parts = [f"{counter[s]} {s.value}" for s in _SEVERITY_ORDER if counter[s]]
    return ", ".join(parts) if parts else "none"


def build_summary(
    assessment: RiskAssessment, findings: list[Finding], diff: DiffSummary | None
) -> ReportSummary:
    deterministic = [f for f in findings if f.provenance != Provenance.AI_HYPOTHESIS]
    introduced = [f for f in deterministic if f.introduced == Introduced.INTRODUCED]
    other = [f for f in deterministic if f.introduced != Introduced.INTRODUCED]

    sentences = [f"Verdict: {VERDICT_LABELS[assessment.final_verdict]}."]
    if diff is not None:
        sentences.append(
            f"The PR changes {len(diff.files)} file(s) "
            f"(+{diff.total_additions}/-{diff.total_deletions})."
        )
    sentences.append(
        f"Findings introduced by this PR: {len(introduced)} ({_counts(introduced)})."
        + (f" Other findings in touched code: {len(other)}." if other else "")
    )
    decisive = [t for t in assessment.triggers if t.verdict == assessment.final_verdict]
    if decisive:
        sentences.append(decisive[0].explanation)
    elif assessment.final_verdict == Verdict.LOW_RISK:
        sentences.append("No significant risks were detected within the analysis performed.")
    if assessment.coverage.level != "high":
        sentences.append(
            f"Coverage is {assessment.coverage.level}; see Coverage for what was not analysed."
        )

    actions: list[RecommendedAction] = []
    for trigger in assessment.triggers:
        text = _ACTION_TEMPLATES.get(trigger.rule_id)
        if text and all(a.text != text for a in actions):
            actions.append(RecommendedAction(text=text, finding_ids=trigger.finding_ids))
    return ReportSummary(deterministic=" ".join(sentences), recommended_actions=actions)
