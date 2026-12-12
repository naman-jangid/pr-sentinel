"""Normalisation: dedupe across sources and assign stable display ids (risk model §4)."""

from __future__ import annotations

from app.schemas.enums import Category, Confidence, Severity
from app.schemas.findings import Finding

_SEVERITY_ORDER = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW, Severity.INFO]
_CONFIDENCE_ORDER = [Confidence.HIGH, Confidence.MEDIUM, Confidence.LOW]


def _dedup_key(finding: Finding) -> tuple[object, ...]:
    if finding.vulnerability_id and finding.package_name:
        ids = frozenset([finding.vulnerability_id, *finding.vulnerability_aliases])
        return (
            "vuln",
            finding.package_ecosystem,
            finding.package_name,
            finding.package_version,
            ids,
        )
    if finding.category == Category.SUPPLY_CHAIN_SIGNAL and finding.package_name:
        return ("signal", finding.package_ecosystem, finding.package_name, finding.rule_id)
    if finding.file_path is not None and finding.line_start is not None:
        # Same-provenance only: a heuristic on a scanner-flagged line stays a separate finding,
        # so provenance stays distinguishable and rule-based floors still see its rule id.
        return ("code", finding.provenance, finding.category, finding.file_path, finding.line_start)
    if finding.file_path is not None:
        return ("file", finding.category, finding.file_path, finding.rule_id)
    return ("other", finding.fingerprint)


def _merge(primary: Finding, other: Finding) -> Finding:
    sources = list(dict.fromkeys([*primary.sources, *other.sources]))
    severity = min(primary.severity, other.severity, key=_SEVERITY_ORDER.index)
    confidence = min(primary.confidence, other.confidence, key=_CONFIDENCE_ORDER.index)
    if len(sources) > len(primary.sources) and set(other.sources) - set(primary.sources):
        idx = _CONFIDENCE_ORDER.index(confidence)  # independent corroboration → one step up
        confidence = _CONFIDENCE_ORDER[max(0, idx - 1)]
    return primary.model_copy(
        update={
            "sources": sources,
            "severity": severity,
            "confidence": confidence,
            "evidence": [*primary.evidence, *other.evidence],
            "vulnerability_aliases": sorted(
                set(primary.vulnerability_aliases) | set(other.vulnerability_aliases)
            ),
        }
    )


def sort_key(finding: Finding) -> tuple[int, int, str, int]:
    return (
        _SEVERITY_ORDER.index(finding.severity),
        _CONFIDENCE_ORDER.index(finding.confidence),
        finding.file_path or finding.package_name or "",
        finding.line_start or 0,
    )


def normalize(findings: list[Finding]) -> list[Finding]:
    merged: dict[tuple[object, ...], Finding] = {}
    for finding in findings:
        key = _dedup_key(finding)
        merged[key] = _merge(merged[key], finding) if key in merged else finding
    ordered = sorted(merged.values(), key=sort_key)
    return [f.model_copy(update={"display_id": f"F{i}"}) for i, f in enumerate(ordered, start=1)]
