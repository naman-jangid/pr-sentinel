"""Semgrep adapter: vendored community rules + PR Sentinel rules, changed files only."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from app.ingestion.classify import detect_language, is_test_path
from app.ingestion.workspace import UnsafePathError, safe_join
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
from app.schemas.pr import DiffSummary, Workspace

TIMEOUT_S = 240.0
CUSTOM_RULES = RULES_DIR / "semgrep"
SEMGREP_LANGUAGES = frozenset({"python", "javascript", "typescript"})
_MAX_REPORT_BYTES = 20 * 1024 * 1024
_MAX_TARGETS = 300
_SEVERITY = {"ERROR": Severity.HIGH, "WARNING": Severity.MEDIUM, "INFO": Severity.LOW}
_CONFIDENCE = {"HIGH": Confidence.HIGH, "MEDIUM": Confidence.MEDIUM, "LOW": Confidence.LOW}


def is_workflow_path(path: str) -> bool:
    return path.startswith(".github/workflows/") and path.endswith((".yml", ".yaml"))


def select_targets(diff: DiffSummary) -> list[str]:
    """Changed (not removed) files Semgrep has rules for, excluding generated code."""
    targets = [
        f.path
        for f in diff.files
        if f.status != "removed"
        and not f.is_generated
        and (f.language in SEMGREP_LANGUAGES or is_workflow_path(f.path))
    ]
    return sorted(targets)[:_MAX_TARGETS]


_RULE_PACKS = {
    "python": ("python",),
    "javascript": ("javascript", "typescript"),
    "typescript": ("javascript", "typescript"),
    "workflow": ("yaml/github-actions",),
}


def rule_configs(rules_dir: Path, targets: list[str]) -> list[Path]:
    """Only the vendored packs for the languages present (rule parsing dominates runtime)."""
    kinds = {"workflow" if is_workflow_path(t) else detect_language(t) for t in targets}
    packs = sorted({pack for k in kinds if k in _RULE_PACKS for pack in _RULE_PACKS[k]})
    return [rules_dir / pack for pack in packs if (rules_dir / pack).is_dir()]


def build_command(rules_dir: Path, report_path: Path, targets: list[str]) -> list[str]:
    configs = [arg for c in rule_configs(rules_dir, targets) for arg in ("--config", str(c))]
    return [
        "semgrep",
        "scan",
        *configs,
        "--config",
        str(CUSTOM_RULES),
        "--json",
        "--output",
        str(report_path),
        "--metrics=off",
        "--disable-version-check",
        "--disable-nosem",  # inline suppressions in the PR must not hide findings
        "--x-ignore-semgrepignore-files",  # repository-controlled ignore files are not honoured
        "--no-git-ignore",
        "--timeout",
        "20",
        "--max-target-bytes",
        "1000000",
        "--jobs",
        "1",
        "--quiet",
        "--",
        *targets,
    ]


def _added_lines(diff: DiffSummary, path: str) -> set[int]:
    return {line for hunk in diff.hunks.get(path, []) for line in hunk.added_lines}


def _snippet(repo_dir: Path, path: str, start: int, end: int) -> str | None:
    try:
        lines = safe_join(repo_dir, path).read_text(encoding="utf-8", errors="replace").splitlines()
    except (OSError, UnsafePathError):
        return None
    chunk = lines[max(0, start - 1) : min(len(lines), max(end, start), start + 4)]
    return "\n".join(chunk)[:500] or None


def clean_rule_id(check_id: str) -> str:
    """Semgrep prefixes rule ids with the config directory path; strip it."""
    if ".sentinel." in check_id or check_id.startswith("sentinel."):
        return "sentinel." + check_id.split("sentinel.", 1)[1]
    for root in ("python.", "javascript.", "typescript.", "yaml."):
        idx = check_id.find(f".{root}")
        if idx >= 0 and "semgrep-rules" in check_id[:idx]:
            return check_id[idx + 1 :]
    return check_id


def _short_rule(check_id: str) -> str:
    return check_id.rsplit(".", 1)[-1].replace("-", " ")


def parse_report(data: Any, diff: DiffSummary, repo_dir: Path) -> tuple[list[Finding], int]:
    """Returns security findings and the number of Semgrep target errors."""
    if not isinstance(data, dict):
        raise ValueError("semgrep report must be a JSON object")
    findings: dict[tuple[str, str, int], Finding] = {}
    for raw in data.get("results") or []:
        if not isinstance(raw, dict):
            continue
        check_id = str(raw.get("check_id", ""))
        path = str(raw.get("path", ""))
        extra = raw.get("extra") or {}
        metadata = extra.get("metadata") or {}
        rule_id = clean_rule_id(check_id)
        is_custom = rule_id.startswith("sentinel.")
        if not is_custom and metadata.get("category") != "security":
            continue  # style/correctness rules are out of scope for a risk report
        rel = PurePosixPath(path)
        if not path or rel.is_absolute() or ".." in rel.parts:
            continue
        start = int((raw.get("start") or {}).get("line") or 0)
        end = int((raw.get("end") or {}).get("line") or start)
        key = (check_id, path, start)
        if key in findings or start <= 0:
            continue
        severity = _SEVERITY.get(str(extra.get("severity", "")).upper(), Severity.MEDIUM)
        if str(metadata.get("severity", "")).lower() == "critical" and is_custom:
            severity = Severity.CRITICAL
        confidence = _CONFIDENCE.get(str(metadata.get("confidence", "")).upper(), Confidence.MEDIUM)
        added = _added_lines(diff, path)
        introduced = (
            Introduced.INTRODUCED if added & set(range(start, end + 1)) else Introduced.PRE_EXISTING
        )
        category = Category.CI_CD if is_workflow_path(path) else Category.SAST
        message = " ".join(str(extra.get("message", "")).split())[:1000]
        cwe = metadata.get("cwe")
        cwe_text = (cwe[0] if isinstance(cwe, list) and cwe else cwe) or None
        findings[key] = Finding(
            fingerprint=hashlib.sha256(f"semgrep|{rule_id}|{path}|{start}".encode()).hexdigest()[
                :32
            ],
            provenance=Provenance.SCANNER,
            sources=[ScannerName.SEMGREP],
            rule_id=rule_id,
            category=category,
            severity=severity,
            confidence=Confidence.LOW if is_test_path(path) else confidence,
            title=_short_rule(rule_id).capitalize()
            + (f" ({cwe_text.split(':')[0]})" if cwe_text else ""),
            description=message or f"Semgrep rule {check_id} matched.",
            file_path=path,
            line_start=start,
            line_end=end,
            introduced=introduced,
            evidence=[
                EvidenceRef(
                    kind="scanner_output",
                    source=ScannerName.SEMGREP,
                    file_path=path,
                    line_start=start,
                    line_end=end,
                    snippet=_snippet(repo_dir, path, start, end),
                    detail=f"Semgrep rule {rule_id}"
                    + (
                        " on a line added by this PR."
                        if introduced == Introduced.INTRODUCED
                        else " on code not changed by this PR."
                    ),
                )
            ],
            remediation=str(metadata.get("fix") or "") or None,
        )
    errors = data.get("errors") or []
    return list(findings.values()), len(errors) if isinstance(errors, list) else 0


async def scan(
    workspace: Workspace, diff: DiffSummary, rules_dir: Path | None, tool_version: str | None
) -> tuple[ScannerRun, list[Finding]]:
    started = datetime.now(UTC)
    t0 = time.monotonic()
    targets = select_targets(diff)

    def run(
        status: ScannerStatus, reason: str | None = None, count: int = 0, code: int | None = None
    ) -> ScannerRun:
        return ScannerRun(
            scanner=ScannerName.SEMGREP,
            status=status,
            tool_version=tool_version,
            started_at=started,
            duration_ms=int((time.monotonic() - t0) * 1000),
            exit_code=code,
            findings_count=count,
            targets_count=len(targets),
            applicable=bool(targets),
            reason=reason,
        )

    if not targets:
        return run(
            ScannerStatus.SKIPPED, "No changed Python, JavaScript, TypeScript or workflow files"
        ), []
    if rules_dir is None or not rules_dir.is_dir():
        return run(
            ScannerStatus.FAILED, "Semgrep rule packs are not available in this environment"
        ), []
    report_path = workspace.out_dir / "semgrep.json"
    result = await run_command(
        build_command(rules_dir, report_path, targets),
        timeout_s=TIMEOUT_S,
        cwd=workspace.repo_dir,
        env_extra={"SEMGREP_SEND_METRICS": "off", "SEMGREP_ENABLE_VERSION_CHECK": "0"},
        max_stdout=64 * 1024,
    )
    if result.error == "not_found":
        return run(ScannerStatus.FAILED, "Semgrep is not installed in this environment"), []
    if result.timed_out:
        return run(ScannerStatus.TIMED_OUT, f"Semgrep exceeded {TIMEOUT_S:.0f}s"), []
    # Exit 0 = no findings, 1 = findings; anything else is an error.
    if result.exit_code not in (0, 1):
        return run(
            ScannerStatus.FAILED,
            f"Semgrep exited with code {result.exit_code}",
            code=result.exit_code,
        ), []
    try:
        if report_path.stat().st_size > _MAX_REPORT_BYTES:
            return run(ScannerStatus.FAILED, "Semgrep report exceeded the size limit"), []
        findings, errors = parse_report(
            json.loads(report_path.read_text(encoding="utf-8")), diff, workspace.repo_dir
        )
    except (OSError, ValueError) as exc:
        return run(
            ScannerStatus.FAILED, f"Semgrep report could not be parsed ({type(exc).__name__})"
        ), []
    reason = f"{errors} file(s) could not be fully analysed" if errors else None
    return run(ScannerStatus.SUCCEEDED, reason, len(findings), result.exit_code), findings
