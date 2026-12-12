"""LangGraph state (docs/architecture.md §5.1). No checkpointer, so plain objects are fine."""

from __future__ import annotations

import operator
import uuid
from typing import Annotated, Any, TypedDict

from pydantic import BaseModel

from app.ingestion.workspace import WorkspaceDirs
from app.llm.context import LLMContext
from app.schemas.ai import AIAnalysis, AIResult, TokenUsage
from app.schemas.assessment import ReportSummary, RiskAssessment, RiskGroup
from app.schemas.deps import DependencyChange, PackageMetadata, PackageSignal
from app.schemas.enums import AIMode, AIStatus, SourceType
from app.schemas.findings import Finding, NodeError, ScannerRun
from app.schemas.pr import DiffSummary, PRMetadata, PRRef, Workspace
from app.schemas.repo import BlastRadius, SourceFile


def merge_dicts(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    return {**(left or {}), **(right or {})}


class AnalysisRequest(BaseModel):
    analysis_id: uuid.UUID
    source_type: SourceType
    pr_ref: PRRef | None = None
    scenario_key: str | None = None
    ai_mode: AIMode = AIMode.AUTO


class AnalysisState(TypedDict, total=False):
    request: AnalysisRequest
    pr: PRMetadata
    dirs: WorkspaceDirs
    workspace: Workspace
    diff: DiffSummary
    simulated: list[str]

    # Parallel branches append to these (reducers merge their updates).
    raw_findings: Annotated[list[Finding], operator.add]
    scanner_runs: Annotated[list[ScannerRun], operator.add]
    node_errors: Annotated[list[NodeError], operator.add]
    limitations: Annotated[list[str], operator.add]
    capabilities: Annotated[list[str], operator.add]
    not_analysed: Annotated[list[str], operator.add]

    # Dependency intelligence (fan-out from analyze_dependency_changes).
    dependency_changes: list[DependencyChange]
    package_metadata: Annotated[dict[str, PackageMetadata], merge_dicts]
    guarddog_signals: Annotated[dict[str, list[PackageSignal]], merge_dicts]

    # Repository intelligence.
    head_sources: list[SourceFile]
    base_sources: list[SourceFile]
    blast_radius: BlastRadius

    findings: list[Finding]
    risk_groups: list[RiskGroup]
    assessment: RiskAssessment
    summary: ReportSummary
    ai_status: AIStatus
    ai_skip_reason: str | None
    ai_error: str | None
    ai_raw: AIAnalysis
    ai_context: LLMContext
    ai_usage: TokenUsage
    ai_result: AIResult
