"""LangGraph state (docs/architecture.md §5.1). No checkpointer, so plain objects are fine."""

from __future__ import annotations

import operator
import uuid
from typing import Annotated, TypedDict

from pydantic import BaseModel

from app.ingestion.workspace import WorkspaceDirs
from app.schemas.assessment import ReportSummary, RiskAssessment
from app.schemas.enums import AIMode, AIStatus, SourceType
from app.schemas.findings import Finding, NodeError, ScannerRun
from app.schemas.pr import DiffSummary, PRMetadata, PRRef, Workspace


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

    findings: list[Finding]
    assessment: RiskAssessment
    summary: ReportSummary
    ai_status: AIStatus
    ai_skip_reason: str | None
