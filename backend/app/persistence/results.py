"""Persist a finished workflow run in one transaction."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.models import Analysis
from app.models import Finding as FindingRow
from app.persistence.db import Database
from app.risk_engine.explain import BASE_LIMITATIONS
from app.schemas.enums import AIStatus, AnalysisStatus, Completeness
from app.schemas.findings import Finding


def finding_row(analysis_id: Any, f: Finding) -> FindingRow:
    return FindingRow(
        id=f.id,
        analysis_id=analysis_id,
        display_id=f.display_id,
        fingerprint=f.fingerprint,
        provenance=f.provenance.value,
        sources=[s.value for s in f.sources],
        rule_id=f.rule_id,
        category=f.category.value,
        severity=f.severity.value,
        confidence=f.confidence.value,
        title=f.title,
        description=f.description,
        file_path=f.file_path,
        line_start=f.line_start,
        line_end=f.line_end,
        package_name=f.package_name,
        package_ecosystem=f.package_ecosystem,
        package_version=f.package_version,
        vulnerability_id=f.vulnerability_id,
        vulnerability_aliases=f.vulnerability_aliases,
        introduced=f.introduced.value,
        evidence=[e.model_dump(mode="json") for e in f.evidence],
        remediation=f.remediation,
        risk_group_ids=f.risk_group_ids,
        review_status=f.review_status.value,
        ai_validation=f.ai_validation,
        signal_weight=f.signal_weight,
        reach=f.reach,
    )


async def save_results(db: Database, state: Any) -> None:
    request = state["request"]
    assessment = state["assessment"]
    workspace = state.get("workspace")
    diff = state.get("diff")
    pr = state["pr"]
    findings: list[Finding] = state.get("findings", [])
    limitations = list(dict.fromkeys([*BASE_LIMITATIONS, *state.get("limitations", [])]))
    complete = assessment.coverage.level == "high" and not state.get("node_errors")

    async with db.sessionmaker() as session, session.begin():
        analysis = await session.get(Analysis, request.analysis_id)
        if analysis is None:
            raise LookupError("analysis row disappeared")
        for finding in findings:
            session.add(finding_row(analysis.id, finding))
        analysis.status = AnalysisStatus.COMPLETED.value
        analysis.completeness = (Completeness.FULL if complete else Completeness.PARTIAL).value
        analysis.pr_metadata = {
            **pr.model_dump(mode="json"),
            "simulated": state.get("simulated", []),
        }
        if workspace is not None:
            analysis.base_sha = workspace.base_sha
            analysis.head_sha = workspace.head_sha
            analysis.merge_base_sha = workspace.merge_base_sha
        analysis.changed_files = [f.model_dump(mode="json") for f in diff.files] if diff else []
        analysis.scanner_runs = [r.model_dump(mode="json") for r in state.get("scanner_runs", [])]
        analysis.dependency_changes = [
            c.model_dump(mode="json") for c in state.get("dependency_changes", [])
        ]
        blast_radius = state.get("blast_radius")
        analysis.blast_radius = blast_radius.model_dump(mode="json") if blast_radius else None
        analysis.risk_groups = [g.model_dump(mode="json") for g in state.get("risk_groups", [])]
        analysis.assessment = assessment.model_dump(mode="json")
        analysis.coverage = assessment.coverage.model_dump(mode="json")
        analysis.summary = state["summary"].model_dump(mode="json")
        analysis.limitations = limitations
        analysis.risk_score = assessment.score
        analysis.deterministic_verdict = assessment.deterministic_verdict.value
        analysis.ai_adjusted_verdict = (
            assessment.ai_adjusted_verdict.value if assessment.ai_adjusted_verdict else None
        )
        analysis.final_verdict = assessment.final_verdict.value
        analysis.ai_status = state.get("ai_status", AIStatus.NOT_REQUESTED).value
        analysis.ai_skip_reason = state.get("ai_skip_reason")
        analysis.ai_error = state.get("ai_error")
        ai_result = state.get("ai_result")
        analysis.ai_result = ai_result.model_dump(mode="json") if ai_result else None
        analysis.completed_at = datetime.now(UTC)
