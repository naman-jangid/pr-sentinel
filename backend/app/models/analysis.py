"""ORM models (SPEC §7). Four tables; report sections are validated JSONB on `analyses`."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.schemas.enums import (
    AIMode,
    AIStatus,
    AnalysisStatus,
    Completeness,
    Confidence,
    Introduced,
    Provenance,
    ReviewDecisionType,
    ReviewStatus,
    Severity,
    SourceType,
    StepStatus,
    Verdict,
    values,
)


def _in(column: str, enum_cls: type[StrEnum], nullable: bool = False) -> str:
    allowed = ", ".join(f"'{v}'" for v in values(enum_cls))
    expr = f"{column} IN ({allowed})"
    return f"{column} IS NULL OR {expr}" if nullable else expr


def _tstz(nullable: bool = True) -> Mapped[datetime | None]:
    return mapped_column(DateTime(timezone=True), nullable=nullable)


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_type: Mapped[str] = mapped_column(String(16))
    owner: Mapped[str | None] = mapped_column(String(39))
    repo: Mapped[str | None] = mapped_column(String(100))
    pr_number: Mapped[int | None] = mapped_column(Integer)
    pr_url: Mapped[str | None] = mapped_column(Text)
    scenario_key: Mapped[str | None] = mapped_column(String(64))

    status: Mapped[str] = mapped_column(String(16), default=AnalysisStatus.QUEUED.value)
    completeness: Mapped[str | None] = mapped_column(String(16))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)

    base_sha: Mapped[str | None] = mapped_column(String(40))
    head_sha: Mapped[str | None] = mapped_column(String(40))
    merge_base_sha: Mapped[str | None] = mapped_column(String(40))

    engine_version: Mapped[str] = mapped_column(String(32))
    policy_hash: Mapped[str | None] = mapped_column(String(80))
    policy_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    ai_mode: Mapped[str] = mapped_column(String(16), default=AIMode.AUTO.value)
    ai_status: Mapped[str] = mapped_column(String(16), default=AIStatus.NOT_REQUESTED.value)
    ai_skip_reason: Mapped[str | None] = mapped_column(String(64))
    ai_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ai_error: Mapped[str | None] = mapped_column(Text)

    risk_score: Mapped[float | None] = mapped_column(Float)
    deterministic_verdict: Mapped[str | None] = mapped_column(String(24))
    ai_adjusted_verdict: Mapped[str | None] = mapped_column(String(24))
    final_verdict: Mapped[str | None] = mapped_column(String(24))
    human_override: Mapped[str | None] = mapped_column(String(24))
    human_override_reason: Mapped[str | None] = mapped_column(Text)

    review_token_hash: Mapped[str | None] = mapped_column(String(64))
    requester_ip_hash: Mapped[str | None] = mapped_column(String(64))

    # Report sections — each validated by a Pydantic model before being written.
    pr_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    changed_files: Mapped[list[Any] | None] = mapped_column(JSONB)
    dependency_changes: Mapped[list[Any] | None] = mapped_column(JSONB)
    scanner_runs: Mapped[list[Any] | None] = mapped_column(JSONB)
    blast_radius: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    risk_groups: Mapped[list[Any] | None] = mapped_column(JSONB)
    assessment: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ai_analysis: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    llm_usage: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    coverage: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    limitations: Mapped[list[Any] | None] = mapped_column(JSONB)
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = _tstz()
    completed_at: Mapped[datetime | None] = _tstz()

    steps: Mapped[list[AnalysisStep]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", passive_deletes=True
    )
    findings: Mapped[list[Finding]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint(_in("source_type", SourceType), name="source_type"),
        CheckConstraint(_in("status", AnalysisStatus), name="status"),
        CheckConstraint(_in("completeness", Completeness, nullable=True), name="completeness"),
        CheckConstraint(_in("ai_mode", AIMode), name="ai_mode"),
        CheckConstraint(_in("ai_status", AIStatus), name="ai_status"),
        CheckConstraint(_in("deterministic_verdict", Verdict, nullable=True), name="det_verdict"),
        CheckConstraint(_in("ai_adjusted_verdict", Verdict, nullable=True), name="ai_verdict"),
        CheckConstraint(_in("final_verdict", Verdict, nullable=True), name="final_verdict"),
        CheckConstraint(_in("human_override", Verdict, nullable=True), name="human_override"),
        Index("ix_analyses_requester_created", "requester_ip_hash", "created_at"),
        Index("ix_analyses_pr_head", "owner", "repo", "pr_number", "head_sha"),
        Index("ix_analyses_status", "status"),
    )


class AnalysisStep(Base):
    __tablename__ = "analysis_steps"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    node: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default=StepStatus.PENDING.value)
    started_at: Mapped[datetime | None] = _tstz()
    finished_at: Mapped[datetime | None] = _tstz()
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    message: Mapped[str | None] = mapped_column(Text)

    analysis: Mapped[Analysis] = relationship(back_populates="steps")

    __table_args__ = (
        UniqueConstraint("analysis_id", "node", name="uq_analysis_steps_analysis_node"),
        CheckConstraint(_in("status", StepStatus), name="status"),
    )


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    analysis_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analyses.id", ondelete="CASCADE"))
    display_id: Mapped[str] = mapped_column(String(16))
    fingerprint: Mapped[str] = mapped_column(String(64))
    provenance: Mapped[str] = mapped_column(String(16))
    sources: Mapped[list[str]] = mapped_column(ARRAY(String(32)), default=list)
    rule_id: Mapped[str | None] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    file_path: Mapped[str | None] = mapped_column(Text)
    line_start: Mapped[int | None] = mapped_column(Integer)
    line_end: Mapped[int | None] = mapped_column(Integer)
    package_name: Mapped[str | None] = mapped_column(Text)
    package_ecosystem: Mapped[str | None] = mapped_column(String(16))
    package_version: Mapped[str | None] = mapped_column(String(128))
    vulnerability_id: Mapped[str | None] = mapped_column(String(128))
    vulnerability_aliases: Mapped[list[str]] = mapped_column(ARRAY(String(128)), default=list)
    introduced: Mapped[str] = mapped_column(String(16), default=Introduced.UNKNOWN.value)
    evidence: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    remediation: Mapped[str | None] = mapped_column(Text)
    risk_group_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    review_status: Mapped[str] = mapped_column(String(24), default=ReviewStatus.UNREVIEWED.value)
    ai_validation: Mapped[str | None] = mapped_column(String(16))
    signal_weight: Mapped[float | None] = mapped_column(Float)
    reach: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    analysis: Mapped[Analysis] = relationship(back_populates="findings")

    __table_args__ = (
        UniqueConstraint("analysis_id", "display_id", name="uq_findings_analysis_display"),
        Index("ix_findings_analysis_provenance", "analysis_id", "provenance"),
        CheckConstraint(_in("provenance", Provenance), name="provenance"),
        CheckConstraint(_in("severity", Severity), name="severity"),
        CheckConstraint(_in("confidence", Confidence), name="confidence"),
        CheckConstraint(_in("introduced", Introduced), name="introduced"),
        CheckConstraint(_in("review_status", ReviewStatus), name="review_status"),
        CheckConstraint(
            "ai_validation IS NULL OR ai_validation IN ('validated', 'rejected')",
            name="ai_validation",
        ),
    )


class ReviewDecision(Base):
    __tablename__ = "review_decisions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    finding_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("findings.id", ondelete="SET NULL")
    )
    decision: Mapped[str] = mapped_column(String(32))
    new_verdict: Mapped[str | None] = mapped_column(String(24))
    reason: Mapped[str] = mapped_column(Text)
    reviewer_label: Mapped[str | None] = mapped_column(String(100))
    original_classification: Mapped[str] = mapped_column(String(32))
    updated_classification: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(_in("decision", ReviewDecisionType), name="decision"),
        CheckConstraint(_in("new_verdict", Verdict, nullable=True), name="new_verdict"),
        CheckConstraint("length(btrim(reason)) > 0", name="reason_required"),
    )
