"""HTTP API request/response models (SPEC §8). Mirrored in frontend/types/api.ts."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.ai import AIResult
from app.schemas.assessment import ReportSummary, RiskAssessment, RiskGroup
from app.schemas.deps import DependencyChange
from app.schemas.enums import (
    AIMode,
    AIStatus,
    AnalysisStatus,
    Completeness,
    ReviewDecisionType,
    ReviewStatus,
    SourceType,
    StepStatus,
    Verdict,
)
from app.schemas.findings import Finding, ScannerRun
from app.schemas.pr import ChangedFile
from app.schemas.repo import BlastRadius


class AnalysisOptions(BaseModel):
    ai_mode: AIMode = AIMode.AUTO


class CreateAnalysisRequest(BaseModel):
    pr_url: str = Field(max_length=300)
    options: AnalysisOptions = Field(default_factory=AnalysisOptions)


class CreateDemoAnalysisRequest(BaseModel):
    options: AnalysisOptions = Field(default_factory=AnalysisOptions)


class AnalysisLinks(BaseModel):
    self: str
    report: str


class CreateAnalysisResponse(BaseModel):
    analysis_id: uuid.UUID
    status: AnalysisStatus
    review_token: str  # returned once; store client-side
    links: AnalysisLinks


class StepView(BaseModel):
    node: str
    label: str
    status: StepStatus
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None
    message: str | None = None


class PRView(BaseModel):
    source_type: SourceType
    url: str | None = None  # GitHub URL; None for fixtures
    owner: str | None = None
    repo: str | None = None
    number: int | None = None
    scenario_key: str | None = None
    title: str | None = None
    author: str | None = None
    base_ref: str | None = None
    head_ref: str | None = None
    head_sha: str | None = None


class AnalysisError(BaseModel):
    code: str
    message: str


class AnalysisView(BaseModel):
    id: uuid.UUID
    status: AnalysisStatus
    completeness: Completeness | None = None
    error: AnalysisError | None = None
    pr: PRView
    steps: list[StepView]
    final_verdict: Verdict | None = None
    risk_score: int | None = None  # display score (nearest 5)
    is_demo: bool
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class VerdictView(BaseModel):
    final: Verdict
    deterministic: Verdict
    ai_adjusted: Verdict | None = None
    human_override: Verdict | None = None


class AIView(BaseModel):
    status: AIStatus
    skip_reason: str | None = None  # not_configured | disabled_by_request | low_signal | ...
    error: str | None = None  # set when status == failed
    result: AIResult | None = None


class HumanOverrideView(BaseModel):
    verdict: Verdict
    reason: str


class ReviewTarget(BaseModel):
    type: Literal["finding", "analysis"]
    finding_id: str | None = None  # display id ("F3") when type == finding


class CreateReviewRequest(BaseModel):
    target: ReviewTarget
    decision: ReviewDecisionType
    reason: str = Field(min_length=1, max_length=2000)
    new_verdict: Verdict | None = None  # required for override_verdict
    reviewer_label: str | None = Field(None, max_length=100)


class ReviewView(BaseModel):
    review_id: uuid.UUID
    finding_id: str | None  # display id, None for analysis-level decisions
    decision: ReviewDecisionType
    new_verdict: Verdict | None = None
    reason: str
    reviewer_label: str | None = None
    original_classification: str
    updated_classification: str
    created_at: datetime


class CreateReviewResponse(BaseModel):
    review: ReviewView
    finding_status: ReviewStatus | None = None
    risk_score: int
    final_verdict: Verdict  # after re-scoring and any human override


class ReportView(BaseModel):
    analysis: AnalysisView
    verdict: VerdictView
    assessment: RiskAssessment
    summary: ReportSummary
    findings: list[Finding]
    scanner_runs: list[ScannerRun]
    changed_files: list[ChangedFile]
    limitations: list[str]
    ai: AIView
    dependency_changes: list[DependencyChange] = Field(default_factory=list)
    blast_radius: BlastRadius | None = None
    risk_groups: list[RiskGroup] = Field(default_factory=list)
    reviews: list[ReviewView] = Field(default_factory=list)
    human_override: HumanOverrideView | None = None
    simulated: list[str] = Field(default_factory=list)  # fixture-only disclosures
    policy_hash: str | None = None
    engine_version: str


class DemoScenarioView(BaseModel):
    key: str
    title: str
    description: str
    simulated: list[str]


class AnalysisListItem(BaseModel):
    id: uuid.UUID
    status: AnalysisStatus
    final_verdict: Verdict | None
    pr: PRView
    created_at: datetime
