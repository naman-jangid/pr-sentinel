"""AI reasoning contract (SPEC section 10). The LLM output is a hypothesis until validated."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.enums import Verdict

InsightType = Literal[
    "intent_mismatch",
    "breaking_change",
    "security_impact",
    "missing_tests",
    "finding_relationship",
    "remediation",
]
SeveritySuggestion = Literal["info", "low", "medium", "high"]
AIConfidence = Literal["low", "medium", "high"]


class AIEvidence(BaseModel):
    finding_id: str | None = None  # must match an existing display_id ("F7")
    file_path: str | None = None  # must be a file whose excerpt was sent
    line_start: int | None = None  # must lie within the excerpt sent for that file
    line_end: int | None = None
    quote: str | None = Field(None, max_length=300)  # must match the file at those lines

    @field_validator("quote", mode="before")
    @classmethod
    def _clip_quote(cls, value: object) -> object:
        # Models sometimes quote a whole function; one long quote used to fail the entire answer.
        # A prefix is still verbatim text, and llm/validator.py still checks it against the file.
        return value[:300] if isinstance(value, str) else value

    package: str | None = None  # must match a dependency change ("npm:name")


class AIInsight(BaseModel):
    type: InsightType
    title: str = Field(max_length=120)
    explanation: str = Field(max_length=1200)
    severity_suggestion: SeveritySuggestion
    confidence: AIConfidence
    evidence: list[AIEvidence] = Field(min_length=1)
    reviewer_questions: list[str] = Field(default_factory=list, max_length=3)


class AIAnalysis(BaseModel):
    """Exactly what the model must return (response schema)."""

    pr_intent_summary: str = Field(max_length=800)
    intent_alignment: Literal["aligned", "partially_aligned", "misaligned", "unclear"]
    insights: list[AIInsight] = Field(default_factory=list, max_length=10)
    recommended_actions: list[str] = Field(default_factory=list, max_length=8)
    uncertainty_notes: list[str] = Field(default_factory=list, max_length=8)


class ValidatedInsight(AIInsight):
    """An insight whose citations passed llm/validator.py (only valid references kept)."""

    id: str  # "AI1"
    status: Literal["validated", "rejected"]
    rejection_reasons: list[str] = Field(default_factory=list)
    dropped_references: int = 0


class TokenUsage(BaseModel):
    input: int | None = None
    output: int | None = None


class AIResult(BaseModel):
    """Stored on the analysis (`ai_result` JSONB) and returned in the report."""

    model: str
    prompt_version: str
    pr_intent_summary: str
    intent_alignment: Literal["aligned", "partially_aligned", "misaligned", "unclear"]
    insights: list[ValidatedInsight]  # validated AND rejected (rejected hidden in UI by default)
    recommended_actions: list[str]
    uncertainty_notes: list[str]
    rejected_claims: int
    escalated_to: Verdict | None = None  # verdict the AI raised the result to, if any
    escalation_insight_ids: list[str] = Field(default_factory=list)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    context_truncated: bool = False
