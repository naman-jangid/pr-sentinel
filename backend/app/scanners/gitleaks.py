"""Gitleaks adapter: scans only the PR's commits (merge_base..head), with redaction."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.logging import redact_text
from app.ingestion.classify import is_test_path
from app.rules import RULES_DIR
from app.scanners.runner import run_command
from app.schemas.enums import (
    Category,
    Confidence,
    Introduced,
    Provenance,
    ScannerName,
    ScannerStatus,
    Severity,
)
from app.schemas.findings import EvidenceRef, Finding, ScannerRun
from app.schemas.pr import Workspace

TIMEOUT_S = 60.0
CONFIG_PATH = RULES_DIR / "gitleaks.toml"
_MAX_REPORT_BYTES = 10 * 1024 * 1024

# Rules whose matches are well-defined live credential formats.
_CRITICAL_RULES = frozenset(
    {
        "aws-access-token",
        "private-key",
        "github-pat",
        "github-fine-grained-pat",
        "github-oauth",
        "github-app-token",
        "github-refresh-token",
        "gitlab-pat",
        "stripe-access-token",
        "gcp-service-account",
        "openai-api-key",
        "anthropic-api-key",
        "slack-bot-token",
        "slack-user-token",
    }
)
_GENERIC_RULES = frozenset({"generic-api-key"})
_EXAMPLE_PATH_PARTS = frozenset({"fixtures", "fixture", "examples", "example", "samples", "docs"})
_DOWNGRADE = {
    Severity.CRITICAL: Severity.HIGH,
    Severity.HIGH: Severity.MEDIUM,
    Severity.MEDIUM: Severity.LOW,
}


class GitleaksLeak(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    rule_id: str = Field(alias="RuleID")
    description: str = Field(default="", alias="Description")
    file: str = Field(alias="File")
    start_line: int = Field(default=0, alias="StartLine")
    end_line: int = Field(default=0, alias="EndLine")
    match: str = Field(default="", alias="Match")
    commit: str = Field(default="", alias="Commit")
    entropy: float = Field(default=0.0, alias="Entropy")


def build_command(workspace: Workspace, report_path: Path, ignore_dir: Path) -> list[str]:
    return [
        "gitleaks",
        "git",
        str(workspace.repo_dir),
        "--log-opts",
        f"{workspace.merge_base_sha}..{workspace.head_sha}",
        "--config",
        str(CONFIG_PATH),
        "--gitleaks-ignore-path",
        str(ignore_dir),  # empty directory: repository .gitleaksignore files are not honoured
        "--redact=100",
        "--no-banner",
        "--no-color",
        "--log-level",
        "warn",
        "--report-format",
        "json",
        "--report-path",
        str(report_path),
        "--exit-code",
        "0",
    ]


def is_example_path(path: str) -> bool:
    parts = {p.lower() for p in PurePosixPath(path).parts[:-1]}
    return is_test_path(path) or bool(parts & _EXAMPLE_PATH_PARTS)


def classify(rule_id: str, path: str) -> tuple[Severity, Confidence]:
    if rule_id in _CRITICAL_RULES:
        severity, confidence = Severity.CRITICAL, Confidence.HIGH
    elif rule_id in _GENERIC_RULES:
        severity, confidence = Severity.MEDIUM, Confidence.LOW
    else:
        severity, confidence = Severity.HIGH, Confidence.MEDIUM
    if is_example_path(path):
        severity, confidence = _DOWNGRADE.get(severity, severity), Confidence.LOW
    return severity, confidence


def _safe_rel_path(value: str) -> str | None:
    rel = PurePosixPath(value)
    if not value or rel.is_absolute() or ".." in rel.parts:
        return None
    return value


def parse_report(data: Any) -> list[Finding]:
    if data is None:
        return []
    if not isinstance(data, list):
        raise ValueError("gitleaks report must be a JSON array")
    findings: dict[tuple[str, str, int], Finding] = {}
    for raw in data:
        try:
            leak = GitleaksLeak.model_validate(raw)
        except ValidationError:
            continue
        path = _safe_rel_path(leak.file)
        if path is None:
            continue
        key = (leak.rule_id, path, leak.start_line)
        if key in findings:
            continue
        severity, confidence = classify(leak.rule_id, path)
        snippet = redact_text(leak.match)[:300] if leak.match else None
        location = f"{path}:{leak.start_line}" if leak.start_line else path
        findings[key] = Finding(
            fingerprint=hashlib.sha256(
                f"gitleaks|{leak.rule_id}|{path}|{leak.start_line}".encode()
            ).hexdigest()[:32],
            provenance=Provenance.SCANNER,
            sources=[ScannerName.GITLEAKS],
            rule_id=leak.rule_id,
            category=Category.SECRET,
            severity=severity,
            confidence=confidence,
            title=f"Possible secret committed ({leak.rule_id})",
            description=(
                f"{leak.description.rstrip('.') + '. ' if leak.description else ''}"
                f"Gitleaks rule '{leak.rule_id}' matched at {location} in a commit of this PR. "
                "The value is redacted. A secret committed in any PR commit remains in git "
                "history even if a later commit removes it."
            ),
            file_path=path,
            line_start=leak.start_line or None,
            line_end=leak.end_line or leak.start_line or None,
            introduced=Introduced.INTRODUCED,
            evidence=[
                EvidenceRef(
                    kind="scanner_output",
                    source=ScannerName.GITLEAKS,
                    file_path=path,
                    line_start=leak.start_line or None,
                    line_end=leak.end_line or leak.start_line or None,
                    snippet=snippet,
                    detail=(
                        f"Rule {leak.rule_id} matched in commit {leak.commit[:12]} "
                        f"(entropy {leak.entropy:.2f}); secret value redacted by Gitleaks."
                    ),
                )
            ],
            remediation=(
                "Remove the credential from the code, revoke and rotate it with the issuing "
                "provider, and load it from a secret manager or environment variable. Because "
                "it is in the PR's git history, rewrite or squash the branch before merging."
            ),
        )
    return list(findings.values())


async def scan(
    workspace: Workspace, tool_version: str | None = None
) -> tuple[ScannerRun, list[Finding]]:
    started = datetime.now(UTC)
    t0 = time.monotonic()
    report_path = workspace.out_dir / "gitleaks.json"
    ignore_dir = workspace.out_dir / "gitleaks-ignore"
    ignore_dir.mkdir(exist_ok=True)
    result = await run_command(
        build_command(workspace, report_path, ignore_dir),
        timeout_s=TIMEOUT_S,
        cwd=workspace.out_dir,
        env_extra={"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"},
        max_stdout=64 * 1024,
    )
    duration = int((time.monotonic() - t0) * 1000)

    def run(status: ScannerStatus, reason: str | None = None, count: int = 0) -> ScannerRun:
        return ScannerRun(
            scanner=ScannerName.GITLEAKS,
            status=status,
            tool_version=tool_version,
            started_at=started,
            duration_ms=duration,
            exit_code=result.exit_code,
            findings_count=count,
            reason=reason,
        )

    if result.error == "not_found":
        return run(ScannerStatus.FAILED, "Gitleaks is not installed in this environment"), []
    if result.timed_out:
        return run(ScannerStatus.TIMED_OUT, f"Gitleaks exceeded {TIMEOUT_S:.0f}s"), []
    if not result.ran or result.exit_code != 0:
        return run(ScannerStatus.FAILED, f"Gitleaks exited with code {result.exit_code}"), []
    try:
        if report_path.stat().st_size > _MAX_REPORT_BYTES:
            return run(ScannerStatus.FAILED, "Gitleaks report exceeded the size limit"), []
        findings = parse_report(json.loads(report_path.read_text(encoding="utf-8") or "null"))
    except (OSError, ValueError) as exc:
        return run(
            ScannerStatus.FAILED, f"Gitleaks report could not be parsed ({type(exc).__name__})"
        ), []
    return run(ScannerStatus.SUCCEEDED, count=len(findings)), findings
