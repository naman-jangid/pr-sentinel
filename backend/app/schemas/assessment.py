"""Risk assessment output (docs/risk-model.md)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.enums import Verdict

DimensionKey = Literal[
    "vulnerability_severity",
    "exploitability",
    "dependency_reputation",
    "code_change",
    "secret_exposure",
    "cicd_config",
]


class DimensionScore(BaseModel):
    key: DimensionKey
    label: str
    weight: float
    score: float  # 0-100
    contribution: float  # weight * score
    driver_finding_ids: list[str] = Field(default_factory=list)  # display ids
    computed: bool = True  # False when the inputs for this dimension were not analysed


class RuleTrigger(BaseModel):
    rule_id: str
    kind: Literal["gate", "floor", "coverage", "ai_escalation"]
    verdict: Verdict
    explanation: str
    finding_ids: list[str] = Field(default_factory=list)


class Coverage(BaseModel):
    level: Literal["high", "medium", "low"]
    analysed: list[str] = Field(default_factory=list)  # human-readable list of what ran
    not_analysed: list[str] = Field(default_factory=list)  # what did not run, and why
    notes: list[str] = Field(default_factory=list)


class PackageRisk(BaseModel):
    ecosystem: str
    name: str
    package_risk: float
    reach: float | None = None
    finding_ids: list[str] = Field(default_factory=list)


class ScoringContext(BaseModel):
    """Inputs besides findings that the engine needs to re-score after a human review."""

    capabilities: list[str] = Field(default_factory=list)
    not_analysed: list[str] = Field(default_factory=list)
    coverage_notes: list[str] = Field(default_factory=list)


class RiskAssessment(BaseModel):
    score: float
    display_score: int  # rounded to nearest 5 (avoid false precision)
    band: Verdict
    dimensions: list[DimensionScore]
    triggers: list[RuleTrigger] = Field(default_factory=list)
    coverage: Coverage
    packages: list[PackageRisk] = Field(default_factory=list)
    deterministic_verdict: Verdict
    ai_adjusted_verdict: Verdict | None = None
    final_verdict: Verdict
    context: ScoringContext | None = None


class RecommendedAction(BaseModel):
    text: str
    finding_ids: list[str] = Field(default_factory=list)


class ReportSummary(BaseModel):
    deterministic: str  # template-generated, always present
    ai: str | None = None  # labelled AI summary, only when AI ran and validated
    recommended_actions: list[RecommendedAction] = Field(default_factory=list)


class RiskGroup(BaseModel):
    """Correlated findings shown as one risk (risk model section 6). Never invents findings."""

    id: str  # stable within an analysis, e.g. "RG1"
    rule_id: str
    title: str
    explanation: str
    finding_ids: list[str] = Field(default_factory=list)  # display ids
    severity: str  # max severity of the member findings
