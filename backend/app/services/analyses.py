"""Analysis creation (quota, review token) and read models for the API."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import __version__
from app.core.errors import ProblemError
from app.models import Analysis, AnalysisStep, ReviewDecision
from app.models import Finding as FindingRow
from app.risk_engine.policy import Policy
from app.schemas.ai import AIResult
from app.schemas.api import (
    AIView,
    AnalysisError,
    AnalysisListItem,
    AnalysisView,
    HumanOverrideView,
    PRView,
    ReportView,
    ReviewView,
    StepView,
    VerdictView,
)
from app.schemas.assessment import ReportSummary, RiskAssessment, RiskGroup
from app.schemas.deps import DependencyChange
from app.schemas.enums import (
    AIMode,
    AIStatus,
    AnalysisStatus,
    Completeness,
    SourceType,
    StepStatus,
    Verdict,
)
from app.schemas.findings import EvidenceRef, Finding, ScannerRun
from app.schemas.pr import ChangedFile, PRRef
from app.schemas.repo import BlastRadius
from app.workflow.steps import STEP_LABELS, STEP_ORDER, STEPS

REVIEW_TOKEN_PREFIX = "rt_"  # noqa: S105 - a prefix, not a secret


def new_review_token() -> str:
    return REVIEW_TOKEN_PREFIX + secrets.token_urlsafe(32)


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def verify_review_token(token: str | None, stored_hash: str | None) -> bool:
    if not token or not stored_hash:
        return False
    return hmac.compare_digest(hash_secret(token), stored_hash)


def hash_ip(ip: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{ip}".encode()).hexdigest()


async def enforce_quota(session: AsyncSession, ip_hash: str, per_hour: int) -> None:
    since = datetime.now(UTC) - timedelta(hours=1)
    count = await session.scalar(
        select(func.count())
        .select_from(Analysis)
        .where(Analysis.requester_ip_hash == ip_hash, Analysis.created_at >= since)
    )
    if (count or 0) >= per_hour:
        raise ProblemError(
            429,
            "rate_limited",
            "Too many analyses",
            f"The limit is {per_hour} analyses per hour. Please try again later.",
            headers={"Retry-After": "600"},
        )


async def create_analysis(
    session: AsyncSession,
    *,
    source_type: SourceType,
    ai_mode: AIMode,
    ip_hash: str,
    policy: Policy,
    pr_ref: PRRef | None = None,
    scenario_key: str | None = None,
) -> tuple[Analysis, str]:
    token = new_review_token()
    analysis = Analysis(
        id=uuid.uuid4(),
        source_type=source_type.value,
        owner=pr_ref.owner if pr_ref else None,
        repo=pr_ref.repo if pr_ref else None,
        pr_number=pr_ref.number if pr_ref else None,
        pr_url=pr_ref.url if pr_ref else None,
        scenario_key=scenario_key,
        status=AnalysisStatus.QUEUED.value,
        engine_version=__version__,
        policy_hash=policy.content_hash(),
        policy_snapshot=policy.model_dump(mode="json"),
        ai_mode=ai_mode.value,
        ai_status=AIStatus.NOT_REQUESTED.value,
        review_token_hash=hash_secret(token),
        requester_ip_hash=ip_hash,
    )
    session.add(analysis)
    for node, _label in STEPS:
        session.add(
            AnalysisStep(analysis_id=analysis.id, node=node, status=StepStatus.PENDING.value)
        )
    await session.commit()
    return analysis, token


async def load_analysis(session: AsyncSession, analysis_id: uuid.UUID) -> Analysis:
    analysis = await session.scalar(
        select(Analysis).options(selectinload(Analysis.steps)).where(Analysis.id == analysis_id)
    )
    if analysis is None:
        raise ProblemError(404, "not_found", "Analysis not found")
    return analysis


def _pr_view(a: Analysis) -> PRView:
    meta: dict[str, Any] = a.pr_metadata or {}
    is_fixture = a.source_type == SourceType.FIXTURE.value
    return PRView(
        source_type=SourceType(a.source_type),
        url=None if is_fixture else a.pr_url,
        owner=None if is_fixture else (meta.get("owner") or a.owner),
        repo=None if is_fixture else (meta.get("repo") or a.repo),
        number=None if is_fixture else a.pr_number,
        scenario_key=a.scenario_key,
        title=meta.get("title"),
        author=meta.get("author"),
        base_ref=meta.get("base_ref"),
        head_ref=meta.get("head_ref"),
        head_sha=a.head_sha or meta.get("head_sha") or None,
    )


def to_view(a: Analysis) -> AnalysisView:
    steps = sorted(a.steps, key=lambda s: STEP_ORDER.get(s.node, 999))
    assessment = a.assessment or {}
    return AnalysisView(
        id=a.id,
        status=AnalysisStatus(a.status),
        completeness=Completeness(a.completeness) if a.completeness else None,
        error=AnalysisError(code=a.error_code, message=a.error_message or "")
        if a.error_code
        else None,
        pr=_pr_view(a),
        steps=[
            StepView(
                node=s.node,
                label=STEP_LABELS.get(s.node, s.node),
                status=StepStatus(s.status),
                started_at=s.started_at,
                finished_at=s.finished_at,
                duration_ms=s.duration_ms,
                message=s.message,
            )
            for s in steps
        ],
        final_verdict=Verdict(a.final_verdict) if a.final_verdict else None,
        risk_score=assessment.get("display_score"),
        is_demo=a.source_type == SourceType.FIXTURE.value,
        created_at=a.created_at,
        started_at=a.started_at,
        completed_at=a.completed_at,
    )


def finding_from_row(row: FindingRow) -> Finding:
    return Finding(
        id=row.id,
        display_id=row.display_id,
        fingerprint=row.fingerprint,
        provenance=row.provenance,
        sources=row.sources,
        rule_id=row.rule_id,
        category=row.category,
        severity=row.severity,
        confidence=row.confidence,
        title=row.title,
        description=row.description,
        file_path=row.file_path,
        line_start=row.line_start,
        line_end=row.line_end,
        package_name=row.package_name,
        package_ecosystem=row.package_ecosystem,
        package_version=row.package_version,
        vulnerability_id=row.vulnerability_id,
        vulnerability_aliases=row.vulnerability_aliases,
        introduced=row.introduced,
        evidence=[EvidenceRef.model_validate(e) for e in row.evidence],
        remediation=row.remediation,
        risk_group_ids=row.risk_group_ids,
        review_status=row.review_status,
        ai_validation=row.ai_validation,
        signal_weight=row.signal_weight,
        reach=row.reach,
    )


async def build_report(session: AsyncSession, a: Analysis) -> ReportView:
    if a.status != AnalysisStatus.COMPLETED.value or a.assessment is None:
        raise ProblemError(
            409, "analysis_not_completed", "The analysis has not completed", f"Status: {a.status}"
        )
    rows = (await session.scalars(select(FindingRow).where(FindingRow.analysis_id == a.id))).all()
    findings = sorted(
        (finding_from_row(r) for r in rows), key=lambda f: int(f.display_id.lstrip("F") or 0)
    )
    assessment = RiskAssessment.model_validate(a.assessment)
    meta: dict[str, Any] = a.pr_metadata or {}
    reviews = await list_reviews(session, a.id, {r.id: r.display_id for r in rows})
    return ReportView(
        analysis=to_view(a),
        verdict=VerdictView(
            final=Verdict(a.final_verdict or assessment.final_verdict),
            deterministic=Verdict(a.deterministic_verdict or assessment.deterministic_verdict),
            ai_adjusted=Verdict(a.ai_adjusted_verdict) if a.ai_adjusted_verdict else None,
            human_override=Verdict(a.human_override) if a.human_override else None,
        ),
        assessment=assessment,
        summary=ReportSummary.model_validate(a.summary or {"deterministic": ""}),
        findings=findings,
        scanner_runs=[ScannerRun.model_validate(r) for r in a.scanner_runs or []],
        changed_files=[ChangedFile.model_validate(f) for f in a.changed_files or []],
        limitations=list(a.limitations or []),
        ai=AIView(
            status=AIStatus(a.ai_status),
            skip_reason=a.ai_skip_reason,
            error=a.ai_error,
            result=AIResult.model_validate(a.ai_result) if a.ai_result else None,
        ),
        dependency_changes=[DependencyChange.model_validate(c) for c in a.dependency_changes or []],
        blast_radius=BlastRadius.model_validate(a.blast_radius) if a.blast_radius else None,
        risk_groups=[RiskGroup.model_validate(g) for g in a.risk_groups or []],
        reviews=reviews,
        human_override=(
            HumanOverrideView(
                verdict=Verdict(a.human_override), reason=a.human_override_reason or ""
            )
            if a.human_override
            else None
        ),
        simulated=list(meta.get("simulated") or []),
        policy_hash=a.policy_hash,
        engine_version=a.engine_version,
    )


async def list_reviews(
    session: AsyncSession, analysis_id: uuid.UUID, display_ids: dict[uuid.UUID, str]
) -> list[ReviewView]:
    rows = (
        await session.scalars(
            select(ReviewDecision)
            .where(ReviewDecision.analysis_id == analysis_id)
            .order_by(ReviewDecision.created_at)
        )
    ).all()
    return [
        ReviewView(
            review_id=r.id,
            finding_id=display_ids.get(r.finding_id) if r.finding_id else None,
            decision=r.decision,
            new_verdict=Verdict(r.new_verdict) if r.new_verdict else None,
            reason=r.reason,
            reviewer_label=r.reviewer_label,
            original_classification=r.original_classification,
            updated_classification=r.updated_classification,
            created_at=r.created_at,
        )
        for r in rows
    ]


async def list_recent(session: AsyncSession, limit: int) -> list[AnalysisListItem]:
    rows = (
        await session.scalars(select(Analysis).order_by(Analysis.created_at.desc()).limit(limit))
    ).all()
    return [
        AnalysisListItem(
            id=a.id,
            status=AnalysisStatus(a.status),
            final_verdict=Verdict(a.final_verdict) if a.final_verdict else None,
            pr=_pr_view(a),
            created_at=a.created_at,
        )
        for a in rows
    ]
