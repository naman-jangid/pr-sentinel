"""Finding, evidence and scanner-run models (SPEC §6.2)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.enums import (
    Category,
    Confidence,
    Introduced,
    Provenance,
    ReviewStatus,
    ScannerName,
    ScannerStatus,
    Severity,
)

EvidenceKind = Literal[
    "code",
    "scanner_output",
    "dependency_metadata",
    "graph_path",
    "pr_metadata",
    "heuristic",
    "sensitive_path",
    "stale_dependent",
    "test_mapping",
    "package_signal",
]


class EvidenceRef(BaseModel):
    kind: EvidenceKind
    source: ScannerName
    file_path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    snippet: str | None = None  # ≤ 20 lines, secrets redacted
    package: str | None = None  # "npm:name@1.2.3"
    related_finding_id: str | None = None
    detail: str


class Finding(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    display_id: str = ""  # assigned during normalisation: "F1", "F2", …
    fingerprint: str
    provenance: Provenance
    sources: list[ScannerName]
    rule_id: str | None = None
    category: Category
    severity: Severity
    confidence: Confidence
    title: str
    description: str
    file_path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    package_name: str | None = None
    package_ecosystem: Literal["npm", "pypi"] | None = None
    package_version: str | None = None
    vulnerability_id: str | None = None
    vulnerability_aliases: list[str] = Field(default_factory=list)
    introduced: Introduced = Introduced.UNKNOWN
    evidence: list[EvidenceRef] = Field(min_length=1)
    remediation: str | None = None
    risk_group_ids: list[str] = Field(default_factory=list)  # "RG1", see RiskGroup.id
    review_status: ReviewStatus = ReviewStatus.UNREVIEWED
    ai_validation: Literal["validated", "rejected"] | None = None
    # Risk-model item value for heuristic findings (section 7); None = severity x confidence.
    signal_weight: float | None = Field(default=None, ge=0, le=1)
    # Import-level reachability factor (section 7.2), set during correlation.
    reach: float | None = Field(default=None, ge=0, le=1)


class ScannerRun(BaseModel):
    scanner: ScannerName
    status: ScannerStatus
    tool_version: str | None = None
    started_at: datetime | None = None
    duration_ms: int | None = None
    exit_code: int | None = None
    findings_count: int = 0
    targets_count: int | None = None
    applicable: bool = True  # whether this scanner was relevant for this PR
    reason: str | None = None  # why skipped / failed, user-facing


class NodeError(BaseModel):
    node: str
    code: str
    message: str
