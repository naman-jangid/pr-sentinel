"""Human review decisions (risk model section 11): record, then re-score stored findings.

No re-scan: the deterministic engine re-runs over the stored findings with the analysis's own
policy snapshot, then the stored (validated) AI escalation is re-applied. A human verdict
override is kept separately and becomes the displayed final verdict.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.core.logging import get_logger
from app.models import Analysis, ReviewDecision
from app.models import Finding as FindingRow
from app.risk_engine.escalation import apply_ai_escalation
from app.risk_engine.explain import build_summary
from app.risk_engine.policy import Policy
from app.risk_engine.score import ScoringInput, assess
from app.schemas.ai import AIResult
from app.schemas.api import CreateReviewRequest, CreateReviewResponse, ReviewView
from app.schemas.assessment import ReportSummary, RiskAssessment
from app.schemas.enums import AnalysisStatus, ReviewDecisionType, ReviewStatus, Verdict
from app.schemas.findings import ScannerRun
from app.schemas.pr import ChangedFile, DiffSummary
from app.schemas.repo import BlastRadius
from app.services.analyses import finding_from_row, verify_review_token

log = get_logger(__name__)

STATUS_FOR_DECISION = {
    ReviewDecisionType.CONFIRM: ReviewStatus.CONFIRMED,
    ReviewDecisionType.FALSE_POSITIVE: ReviewStatus.FALSE_POSITIVE,
    ReviewDecisionType.ACCEPT_RISK: ReviewStatus.ACCEPTED_RISK,
    ReviewDecisionType.NEEDS_INVESTIGATION: ReviewStatus.NEEDS_INVESTIGATION,
}


async def submit_review(
    session: AsyncSession, analysis_id: uuid.UUID, body: CreateReviewRequest, token: str | None
) -> CreateReviewResponse:
    analysis = await session.scalar(
        select(Analysis).where(Analysis.id == analysis_id).with_for_update()
    )
    if analysis is None:
        raise ProblemError(404, "not_found", "Analysis not found")
    if not verify_review_token(token, analysis.review_token_hash):
        raise ProblemError(401, "invalid_review_token", "Invalid or missing review token")
    if analysis.status != AnalysisStatus.COMPLETED.value or analysis.assessment is None:
        raise ProblemError(409, "analysis_not_completed", "The analysis has not completed")
    reason = body.reason.strip()
    if not reason:
        raise ProblemError(422, "reason_required", "A reason is required")

    rows = list(
        (
            await session.scalars(select(FindingRow).where(FindingRow.analysis_id == analysis.id))
        ).all()
    )
    finding_row: FindingRow | None = None
    if body.target.type == "finding":
        if body.decision == ReviewDecisionType.OVERRIDE_VERDICT:
            raise ProblemError(422, "invalid_decision", "Verdict overrides target the analysis")
        finding_row = next((r for r in rows if r.display_id == body.target.finding_id), None)
        if finding_row is None:
            raise ProblemError(404, "finding_not_found", "Finding not found")
        original = finding_row.review_status
        updated = STATUS_FOR_DECISION[body.decision].value
        finding_row.review_status = updated
    else:
        if body.decision != ReviewDecisionType.OVERRIDE_VERDICT or body.new_verdict is None:
            raise ProblemError(
                422,
                "invalid_decision",
                "Analysis reviews must override the verdict with new_verdict",
            )
        original = analysis.final_verdict or ""
        updated = body.new_verdict.value
        analysis.human_override = updated
        analysis.human_override_reason = reason

    decision = ReviewDecision(
        analysis_id=analysis.id,
        finding_id=finding_row.id if finding_row else None,
        decision=body.decision.value,
        new_verdict=body.new_verdict.value if body.new_verdict else None,
        reason=reason,
        reviewer_label=body.reviewer_label,
        original_classification=original,
        updated_classification=updated,
    )
    session.add(decision)
    rescore(analysis, rows)
    await session.commit()
    await session.refresh(decision)
    log.info(
        "audit",
        action="review.submitted",
        analysis_id=str(analysis.id),
        decision=decision.decision,
        finding=finding_row.display_id if finding_row else None,
        final_verdict=analysis.final_verdict,
    )
    return CreateReviewResponse(
        review=ReviewView(
            review_id=decision.id,
            finding_id=finding_row.display_id if finding_row else None,
            decision=body.decision,
            new_verdict=body.new_verdict,
            reason=reason,
            reviewer_label=body.reviewer_label,
            original_classification=original,
            updated_classification=updated,
            created_at=decision.created_at,
        ),
        finding_status=ReviewStatus(finding_row.review_status) if finding_row else None,
        risk_score=RiskAssessment.model_validate(analysis.assessment).display_score,
        final_verdict=Verdict(analysis.final_verdict or Verdict.REVIEW_REQUIRED),
    )


def rescore(analysis: Analysis, rows: list[FindingRow]) -> RiskAssessment:
    """Re-run the deterministic engine over stored findings (with their review status)."""
    if analysis.assessment is None or analysis.policy_snapshot is None:
        raise ProblemError(409, "analysis_not_completed", "The analysis has no stored assessment")
    policy = Policy.model_validate(analysis.policy_snapshot)
    previous = RiskAssessment.model_validate(analysis.assessment)
    context = previous.context
    findings = [finding_from_row(r) for r in rows]
    assessment = assess(
        ScoringInput(
            findings=findings,
            scanner_runs=[ScannerRun.model_validate(r) for r in analysis.scanner_runs or []],
            capabilities=set(context.capabilities) if context else set(),
            not_analysed=list(context.not_analysed) if context else [],
            blast_radius=(
                BlastRadius.model_validate(analysis.blast_radius) if analysis.blast_radius else None
            ),
            coverage_notes=list(context.coverage_notes) if context else [],
        ),
        policy,
    )
    if analysis.ai_result:
        assessment = apply_ai_escalation(
            assessment, AIResult.model_validate(analysis.ai_result).insights, policy
        )
    changed = [ChangedFile.model_validate(f) for f in analysis.changed_files or []]
    diff = DiffSummary(
        files=changed,
        total_additions=sum(f.additions for f in changed),
        total_deletions=sum(f.deletions for f in changed),
    )
    old_summary = ReportSummary.model_validate(analysis.summary or {"deterministic": ""})
    summary = build_summary(assessment, findings, diff)
    analysis.summary = summary.model_copy(update={"ai": old_summary.ai}).model_dump(mode="json")
    analysis.assessment = assessment.model_dump(mode="json")
    analysis.risk_score = assessment.score
    analysis.deterministic_verdict = assessment.deterministic_verdict.value
    analysis.ai_adjusted_verdict = (
        assessment.ai_adjusted_verdict.value if assessment.ai_adjusted_verdict else None
    )
    analysis.final_verdict = analysis.human_override or assessment.final_verdict.value
    return assessment
