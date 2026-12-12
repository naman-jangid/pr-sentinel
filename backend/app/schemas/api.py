"""HTTP API request/response models (SPEC §8). Mirrored in frontend/types/api.ts."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.assessment import ReportSummary, RiskAssessment
from app.schemas.enums import (
    AIMode,
    AIStatus,
    AnalysisStatus,
    Completeness,
    SourceType,
    StepStatus,
    Verdict,
)
from app.schemas.findings import Finding, ScannerRun
from app.schemas.pr import ChangedFile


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
    skip_reason: str | None = None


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
