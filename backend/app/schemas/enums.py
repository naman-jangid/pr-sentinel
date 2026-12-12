"""Domain enumerations (SPEC §6.1). Stored as strings in the database."""

from __future__ import annotations

from enum import StrEnum


class Verdict(StrEnum):
    LOW_RISK = "LOW_RISK"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    HIGH_RISK = "HIGH_RISK"
    BLOCK = "BLOCK"

    @property
    def rank(self) -> int:
        return _VERDICT_ORDER.index(self)


_VERDICT_ORDER = (Verdict.LOW_RISK, Verdict.REVIEW_REQUIRED, Verdict.HIGH_RISK, Verdict.BLOCK)


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Provenance(StrEnum):
    SCANNER = "scanner"
    HEURISTIC = "heuristic"
    AI_HYPOTHESIS = "ai_hypothesis"


class ReviewStatus(StrEnum):
    UNREVIEWED = "unreviewed"
    CONFIRMED = "confirmed"
    FALSE_POSITIVE = "false_positive"
    ACCEPTED_RISK = "accepted_risk"
    NEEDS_INVESTIGATION = "needs_investigation"


class ReviewDecisionType(StrEnum):
    CONFIRM = "confirm"
    FALSE_POSITIVE = "false_positive"
    ACCEPT_RISK = "accept_risk"
    NEEDS_INVESTIGATION = "needs_investigation"
    OVERRIDE_VERDICT = "override_verdict"


class Introduced(StrEnum):
    INTRODUCED = "introduced"
    PRE_EXISTING = "pre_existing"
    UNKNOWN = "unknown"


class Category(StrEnum):
    SAST = "sast"
    DEPENDENCY_VULNERABILITY = "dependency_vulnerability"
    SUPPLY_CHAIN_SIGNAL = "supply_chain_signal"
    SECRET = "secret"  # noqa: S105 - category name, not a secret
    CI_CD = "ci_cd"
    CONFIGURATION = "configuration"
    INTERFACE_CHANGE = "interface_change"
    TEST_GAP = "test_gap"
    SENSITIVE_CHANGE = "sensitive_change"
    API_CONTRACT = "api_contract"
    SCANNER_TAMPERING = "scanner_tampering"
    INTENT_MISMATCH = "intent_mismatch"
    CHANGE_SIZE = "change_size"


class ScannerName(StrEnum):
    SEMGREP = "semgrep"
    GITLEAKS = "gitleaks"
    OSV_SCANNER = "osv_scanner"
    GUARDDOG = "guarddog"
    REGISTRY_METADATA = "registry_metadata"
    SENTINEL_RULES = "sentinel_rules"
    LLM = "llm"


class ScannerStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    SKIPPED = "skipped"


class AnalysisStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class Completeness(StrEnum):
    FULL = "full"
    PARTIAL = "partial"


class SourceType(StrEnum):
    GITHUB = "github"
    FIXTURE = "fixture"


class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


class AIMode(StrEnum):
    AUTO = "auto"
    ALWAYS = "always"
    NEVER = "never"


class AIStatus(StrEnum):
    NOT_REQUESTED = "not_requested"
    SKIPPED = "skipped"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


def values(enum_cls: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_cls]
