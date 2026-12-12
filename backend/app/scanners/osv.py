"""OSV-Scanner adapter: scans changed lockfiles at head and base, diffs the results."""

from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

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

TIMEOUT_S = 120.0
_MAX_REPORT_BYTES = 30 * 1024 * 1024
# Lockfiles OSV-Scanner resolves exact versions from (by file name).
OSV_LOCKFILES = frozenset(
    {
        "package-lock.json",
        "npm-shrinkwrap.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "uv.lock",
        "Pipfile.lock",
        "pdm.lock",
        "go.sum",
        "Cargo.lock",
        "Gemfile.lock",
        "composer.lock",
    }
)
_REQUIREMENTS_RE = re.compile(r"^requirements[\w.-]*\.txt$")
_ECOSYSTEMS = {"npm": "npm", "PyPI": "pypi"}
_ID_PRIORITY = ("MAL-", "GHSA-", "CVE-", "PYSEC-")


def is_osv_lockfile(path: str) -> bool:
    name = PurePosixPath(path).name
    return name in OSV_LOCKFILES or bool(_REQUIREMENTS_RE.match(name))


def lockfile_arg(path: Path) -> str:
    # requirements-*.txt variants are not detected by name; declare the parser explicitly.
    if _REQUIREMENTS_RE.match(path.name) and path.name != "requirements.txt":
        return f"requirements.txt:{path}"
    return str(path)


def build_command(lockfiles: list[Path], report_path: Path) -> list[str]:
    argv = ["osv-scanner", "scan", "source", "--format", "json", "--output", str(report_path)]
    for lock in lockfiles:
        argv += ["-L", lockfile_arg(lock)]
    return argv


@dataclass
class Vuln:
    ecosystem: str
    name: str
    version: str
    ids: list[str]  # group ids + aliases, primary first
    summary: str
    score: float | None
    db_severity: str | None
    fixed: list[str] = field(default_factory=list)
    lockfile: str = ""

    @property
    def primary(self) -> str:
        return self.ids[0]


def _primary_order(ids: list[str]) -> list[str]:
    def rank(i: str) -> tuple[int, str]:
        for n, prefix in enumerate(_ID_PRIORITY):
            if i.startswith(prefix):
                return (n, i)
        return (len(_ID_PRIORITY), i)

    return sorted(dict.fromkeys(ids), key=rank)


def _fixed_versions(vuln: dict[str, Any], name: str) -> list[str]:
    fixed: list[str] = []
    for affected in vuln.get("affected") or []:
        pkg = affected.get("package") or {}
        if pkg.get("name") != name:
            continue
        for rng in affected.get("ranges") or []:
            for event in rng.get("events") or []:
                if isinstance(event, dict) and event.get("fixed"):
                    fixed.append(str(event["fixed"]))
    return list(dict.fromkeys(fixed))[:5]


def parse_report(data: Any, root: Path) -> list[Vuln]:
    """Flatten OSV-Scanner JSON into one entry per (package, version, advisory group)."""
    if data is None:
        return []
    if not isinstance(data, dict):
        raise ValueError("osv-scanner report must be a JSON object")
    out: list[Vuln] = []
    for result in data.get("results") or []:
        source = str(((result or {}).get("source") or {}).get("path") or "")
        try:
            lockfile = str(Path(source).resolve().relative_to(root.resolve()))
        except ValueError:
            lockfile = PurePosixPath(source).name
        for pkg in result.get("packages") or []:
            info = pkg.get("package") or {}
            name, version = str(info.get("name", "")), str(info.get("version", ""))
            ecosystem = str(info.get("ecosystem", ""))
            by_id = {
                v.get("id"): v for v in pkg.get("vulnerabilities") or [] if isinstance(v, dict)
            }
            groups = pkg.get("groups") or [{"ids": [i], "aliases": []} for i in by_id]
            for group in groups:
                ids = [str(i) for i in (group.get("ids") or []) + (group.get("aliases") or [])]
                if not ids:
                    continue
                ordered = _primary_order(ids)
                details = next((by_id[i] for i in group.get("ids") or [] if i in by_id), {})
                score_raw = group.get("max_severity")
                try:
                    score = float(score_raw) if score_raw not in (None, "") else None
                except (TypeError, ValueError):
                    score = None
                db_sev = (details.get("database_specific") or {}).get("severity")
                out.append(
                    Vuln(
                        ecosystem=ecosystem,
                        name=name,
                        version=version,
                        ids=ordered,
                        summary=" ".join(str(details.get("summary") or "").split())[:300],
                        score=score,
                        db_severity=str(db_sev).upper() if db_sev else None,
                        fixed=_fixed_versions(details, name),
                        lockfile=lockfile,
                    )
                )
    return out


def severity_of(v: Vuln) -> tuple[Severity, Confidence]:
    if v.primary.startswith("MAL-"):
        return Severity.CRITICAL, Confidence.HIGH
    if v.score is not None:
        sev = (
            Severity.CRITICAL
            if v.score >= 9.0
            else Severity.HIGH
            if v.score >= 7.0
            else Severity.MEDIUM
            if v.score >= 4.0
            else Severity.LOW
        )
        return sev, Confidence.HIGH
    mapping = {
        "CRITICAL": Severity.CRITICAL,
        "HIGH": Severity.HIGH,
        "MODERATE": Severity.MEDIUM,
        "MEDIUM": Severity.MEDIUM,
        "LOW": Severity.LOW,
    }
    if v.db_severity in mapping:
        return mapping[v.db_severity], Confidence.HIGH
    return Severity.MEDIUM, Confidence.LOW


def _key(v: Vuln) -> tuple[str, str, str, frozenset[str]]:
    return (v.ecosystem, v.name, v.version, frozenset(v.ids))


def to_findings(head: list[Vuln], base: list[Vuln], base_scanned: set[str]) -> list[Finding]:
    """Head vulnerabilities become findings; those also present at base are pre-existing."""
    base_index: dict[tuple[str, str, str], set[str]] = {}
    for b in base:
        base_index.setdefault((b.ecosystem, b.name, b.version), set()).update(b.ids)
    findings: dict[tuple[str, str, str, frozenset[str]], Finding] = {}
    for v in head:
        if _key(v) in findings:
            continue
        in_base = bool(base_index.get((v.ecosystem, v.name, v.version), set()) & set(v.ids))
        introduced = (
            Introduced.PRE_EXISTING
            if in_base and v.lockfile in base_scanned
            else Introduced.INTRODUCED
        )
        severity, confidence = severity_of(v)
        malicious = v.primary.startswith("MAL-")
        eco = _ECOSYSTEMS.get(v.ecosystem)
        fixed = f" Fixed in: {', '.join(v.fixed)}." if v.fixed else " No fixed version listed."
        score = f" (CVSS {v.score:.1f})" if v.score is not None else ""
        findings[_key(v)] = Finding(
            fingerprint=hashlib.sha256(
                f"osv|{v.ecosystem}|{v.name}|{v.version}|{v.primary}".encode()
            ).hexdigest()[:32],
            provenance=Provenance.SCANNER,
            sources=[ScannerName.OSV_SCANNER],
            rule_id=v.primary,
            category=Category.SUPPLY_CHAIN_SIGNAL
            if malicious
            else Category.DEPENDENCY_VULNERABILITY,
            severity=severity,
            confidence=confidence,
            title=(
                f"Known-malicious package: {v.name}@{v.version}"
                if malicious
                else f"{v.primary} in {v.name}@{v.version}"
            ),
            description=(v.summary or "Known vulnerability reported by OSV.") + score + fixed,
            file_path=v.lockfile or None,
            package_name=v.name,
            package_ecosystem=eco,
            package_version=v.version,
            vulnerability_id=v.primary,
            vulnerability_aliases=v.ids[1:],
            introduced=introduced,
            evidence=[
                EvidenceRef(
                    kind="scanner_output",
                    source=ScannerName.OSV_SCANNER,
                    file_path=v.lockfile or None,
                    detail=(
                        f"OSV advisory {v.primary} ({', '.join(v.ids[1:4]) or 'no aliases'}) "
                        f"affects {v.ecosystem} {v.name} {v.version} resolved in "
                        f"{v.lockfile or 'a lockfile'}"
                        + (
                            ", which this PR introduces."
                            if introduced == Introduced.INTRODUCED
                            else "; it was already present before this PR."
                        )
                    ),
                )
            ],
            remediation=(
                "Remove this package and audit any environment where it was installed."
                if malicious
                else (
                    f"Upgrade {v.name} to {v.fixed[0]} or later."
                    if v.fixed
                    else "Check the advisory for mitigations; no fixed version is listed."
                )
            ),
        )
    return list(findings.values())


async def _run(lockfiles: list[Path], out: Path, cwd: Path) -> tuple[str | None, list[Vuln]]:
    result = await run_command(
        build_command(lockfiles, out), timeout_s=TIMEOUT_S, cwd=cwd, max_stdout=64 * 1024
    )
    if result.error == "not_found":
        return "OSV-Scanner is not installed in this environment", []
    if result.timed_out:
        return f"OSV-Scanner exceeded {TIMEOUT_S:.0f}s", []
    # 0 = no vulnerabilities, 1 = vulnerabilities found, 128 = no packages found.
    if result.exit_code == 128:
        return None, []
    if result.exit_code not in (0, 1):
        tail = result.stderr.decode(errors="replace").strip().splitlines()[-1:] or [""]
        return f"OSV-Scanner exited with code {result.exit_code}: {tail[0][:200]}", []
    try:
        if out.stat().st_size > _MAX_REPORT_BYTES:
            return "OSV-Scanner report exceeded the size limit", []
        return None, parse_report(json.loads(out.read_text(encoding="utf-8") or "null"), cwd)
    except (OSError, ValueError) as exc:
        return f"OSV-Scanner report could not be parsed ({type(exc).__name__})", []


async def scan(
    workspace: Workspace, diff: DiffSummary, tool_version: str | None
) -> tuple[ScannerRun, list[Finding]]:
    started = datetime.now(UTC)
    t0 = time.monotonic()
    changed = [f for f in diff.files if is_osv_lockfile(f.path)]
    head_locks = [workspace.repo_dir / f.path for f in changed if f.status != "removed"]
    base_paths = [f.previous_path or f.path for f in changed if f.status != "added"]
    base_locks = [workspace.base_dir / p for p in base_paths if (workspace.base_dir / p).is_file()]

    def run(status: ScannerStatus, reason: str | None = None, count: int = 0) -> ScannerRun:
        return ScannerRun(
            scanner=ScannerName.OSV_SCANNER,
            status=status,
            tool_version=tool_version,
            started_at=started,
            duration_ms=int((time.monotonic() - t0) * 1000),
            findings_count=count,
            targets_count=len(head_locks),
            applicable=bool(changed),
            reason=reason,
        )

    if not changed:
        return run(ScannerStatus.SKIPPED, "No lockfile changed in this PR"), []
    head: list[Vuln] = []
    if head_locks:
        error, head = await _run(
            head_locks, workspace.out_dir / "osv-head.json", workspace.repo_dir
        )
        if error:
            return run(ScannerStatus.FAILED, error), []
    base: list[Vuln] = []
    if base_locks:
        error, base = await _run(
            base_locks, workspace.out_dir / "osv-base.json", workspace.base_dir
        )
        if error:
            return run(ScannerStatus.FAILED, f"base lockfile scan failed: {error}"), []
    base_scanned = {str(p.relative_to(workspace.base_dir)) for p in base_locks}
    findings = to_findings(head, base, base_scanned)
    return run(ScannerStatus.SUCCEEDED, count=len(findings)), findings
