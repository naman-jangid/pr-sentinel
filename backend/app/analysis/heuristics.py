"""PR Sentinel heuristics: scanner tampering, CI/CD and configuration changes, change size.

Pure: inputs are the diff and the head text of changed files. Findings are `heuristic`
provenance and carry the risk-model item value in `signal_weight` (risk model 7.4, 7.6).
"""

from __future__ import annotations

import hashlib
import re
from pathlib import PurePosixPath

from app.schemas.enums import Category, Confidence, Introduced, Provenance, ScannerName, Severity
from app.schemas.findings import EvidenceRef, Finding
from app.schemas.pr import DiffSummary

SCANNER_CONFIG_FILES = frozenset(
    {
        ".semgrepignore",
        ".semgrep.yml",
        ".semgrep.yaml",
        ".gitleaks.toml",
        ".gitleaksignore",
        "gitleaks.toml",
        "osv-scanner.toml",
        ".trivyignore",
        ".snyk",
        ".bandit",
        ".secrets.baseline",
        ".guarddog.yml",
    }
)
_SUPPRESSION = re.compile(
    r"(nosemgrep|\bnosem\b|gitleaks:allow|#\s*nosec\b|pragma:\s*allowlist\s+secret|"
    r"noqa:\s*S\d|osv-scanner:\s*ignore)",
    re.IGNORECASE,
)
_USES = re.compile(r"^\s*-?\s*uses:\s*['\"]?([\w.-]+)/([\w./-]+)@([\w.\-/]+)", re.IGNORECASE)
_FIRST_PARTY_OWNERS = frozenset({"actions", "github"})
_SHA = re.compile(r"^[0-9a-f]{40}$")
_PERMISSIONS = re.compile(
    r"^\s*(permissions:\s*write-all|(contents|id-token|packages|actions|pull-requests|deployments|"
    r"security-events|checks|statuses):\s*write)\b",
    re.IGNORECASE,
)
_PR_TARGET = re.compile(r"\bpull_request_target\b")
_HEAD_CHECKOUT = re.compile(
    r"github\.event\.pull_request\.head\.(sha|ref)|github\.head_ref|refs/pull/", re.IGNORECASE
)
_INFRA_NAME = re.compile(
    r"^(Dockerfile([.-].*)?|.*\.dockerfile|docker-compose[\w.-]*\.ya?ml|compose\.ya?ml|.*\.tf|"
    r"\.env(\..*)?|Containerfile)$",
    re.IGNORECASE,
)
_INFRA_DIRS = frozenset({"k8s", "kubernetes", "helm", "charts", "terraform", "deploy", "infra"})


def is_workflow(path: str) -> bool:
    return path.startswith(".github/workflows/") and path.endswith((".yml", ".yaml"))


def _severity_for(weight: float) -> Severity:
    return Severity.HIGH if weight >= 0.6 else Severity.MEDIUM if weight >= 0.3 else Severity.LOW


def _finding(
    rule_id: str,
    category: Category,
    title: str,
    description: str,
    path: str | None,
    lines: list[int],
    weight: float | None,
    detail: str,
    snippet: str | None = None,
    severity: Severity | None = None,
    confidence: Confidence = Confidence.HIGH,
    remediation: str | None = None,
) -> Finding:
    start = lines[0] if lines else None
    return Finding(
        fingerprint=hashlib.sha256(f"sentinel|{rule_id}|{path}|{start}".encode()).hexdigest()[:32],
        provenance=Provenance.HEURISTIC,
        sources=[ScannerName.SENTINEL_RULES],
        rule_id=rule_id,
        category=category,
        severity=severity or _severity_for(weight or 0.0),
        confidence=confidence,
        title=title,
        description=description,
        file_path=path,
        line_start=start,
        line_end=lines[-1] if lines else None,
        introduced=Introduced.INTRODUCED,
        evidence=[
            EvidenceRef(
                kind="heuristic",
                source=ScannerName.SENTINEL_RULES,
                file_path=path,
                line_start=start,
                line_end=lines[-1] if lines else None,
                snippet=snippet[:500] if snippet else None,
                detail=detail,
            )
        ],
        remediation=remediation,
        signal_weight=weight,
    )


def _added(diff: DiffSummary, path: str, text: str | None) -> list[tuple[int, str]]:
    if text is None:
        return []
    lines = text.splitlines()
    numbers = sorted({n for h in diff.hunks.get(path, []) for n in h.added_lines})
    return [(n, lines[n - 1]) for n in numbers if 0 < n <= len(lines)]


def detect_tampering(diff: DiffSummary, head_texts: dict[str, str]) -> list[Finding]:
    out: list[Finding] = []
    for f in diff.files:
        name = PurePosixPath(f.path).name
        if name in SCANNER_CONFIG_FILES or f.path.startswith(".semgrep/"):
            out.append(
                _finding(
                    "scanner.config_changed",
                    Category.SCANNER_TAMPERING,
                    f"Scanner configuration {f.status}: {name}",
                    "This PR changes security-scanner configuration or ignore rules. PR Sentinel "
                    "ignores repository scanner configuration, but the change may weaken the "
                    "repository's own CI scanning and deserves review.",
                    f.path,
                    [],
                    0.40,
                    f"{f.path} ({f.status}) is a scanner configuration file.",
                    remediation="Confirm with the security owner that this change is intended.",
                )
            )
            continue
        hits = [
            (n, line)
            for n, line in _added(diff, f.path, head_texts.get(f.path))
            if _SUPPRESSION.search(line)
        ]
        if hits:
            markers = sorted(
                {m.group(1).lower() for _, line in hits if (m := _SUPPRESSION.search(line))}
            )
            out.append(
                _finding(
                    "scanner.inline_suppression",
                    Category.SCANNER_TAMPERING,
                    f"Security scanner suppression added ({', '.join(markers)})",
                    f"{len(hits)} added line(s) suppress security-scanner findings. PR Sentinel "
                    "runs Semgrep with inline suppressions disabled, so they do not hide its "
                    "findings, but they may hide findings in the repository's own CI.",
                    f.path,
                    [n for n, _ in hits],
                    0.40,
                    "Suppression markers on added lines "
                    + ", ".join(str(n) for n, _ in hits[:10])
                    + ".",
                    snippet="\n".join(line.strip() for _, line in hits[:5]),
                    remediation="Ask for a justification for each suppression.",
                )
            )
    return out


def detect_ci(diff: DiffSummary, head_texts: dict[str, str]) -> list[Finding]:
    out: list[Finding] = []
    unpinned_total = 0
    for f in diff.files:
        if not is_workflow(f.path) or f.status == "removed":
            continue
        text = head_texts.get(f.path, "")
        out.append(
            _finding(
                "ci.workflow_changed",
                Category.CI_CD,
                f"CI workflow {f.status}: {f.path}",
                "Workflow files run with repository credentials; changes should be reviewed by "
                "someone who owns the CI configuration.",
                f.path,
                [],
                0.20,
                f"{f.path} was {f.status} (+{f.additions}/-{f.deletions}).",
            )
        )
        if _PR_TARGET.search(text) and (m := _HEAD_CHECKOUT.search(text)):
            line_no = text[: m.start()].count("\n") + 1
            out.append(
                _finding(
                    "ci.pull_request_target_checkout",
                    Category.CI_CD,
                    "pull_request_target workflow checks out the PR head",
                    "A pull_request_target workflow runs with a write token and secrets. Checking "
                    "out and building the untrusted PR head in it lets a fork PR run code with "
                    "those privileges.",
                    f.path,
                    [line_no],
                    None,
                    "pull_request_target trigger together with a checkout of the PR head ref.",
                    snippet=text.splitlines()[line_no - 1].strip(),
                    severity=Severity.HIGH,
                    confidence=Confidence.MEDIUM,
                    remediation="Use the pull_request trigger, or never check out or run PR code "
                    "in a pull_request_target job.",
                )
            )
        added = _added(diff, f.path, text)
        for n, line in added:
            m = _USES.match(line)
            if not m or m.group(1).lower() in _FIRST_PARTY_OWNERS or _SHA.match(m.group(3)):
                continue
            if unpinned_total >= 3:
                break
            unpinned_total += 1
            action = f"{m.group(1)}/{m.group(2)}@{m.group(3)}"
            out.append(
                _finding(
                    "ci.unpinned_action",
                    Category.CI_CD,
                    f"Third-party action not pinned: {action}",
                    "A third-party action referenced by tag or branch can change without notice. "
                    "Pin it to a full commit SHA.",
                    f.path,
                    [n],
                    0.15,
                    f"Added line {n} references {action} without a SHA pin.",
                    snippet=line.strip(),
                    remediation="Pin the action to a full 40-character SHA.",
                )
            )
        perms = [(n, line) for n, line in added if _PERMISSIONS.match(line)]
        if perms:
            out.append(
                _finding(
                    "ci.permissions_broadened",
                    Category.CI_CD,
                    "Workflow token permissions broadened",
                    "The PR grants write permissions to the workflow token. Combined with "
                    "untrusted input or unpinned actions this enables repository compromise.",
                    f.path,
                    [n for n, _ in perms],
                    0.30,
                    f"Write permissions added on line(s) {', '.join(str(n) for n, _ in perms)}.",
                    snippet="\n".join(line.strip() for _, line in perms[:5]),
                    remediation="Grant the minimum permissions per job.",
                )
            )
    return out


def detect_config(diff: DiffSummary) -> list[Finding]:
    out: list[Finding] = []
    for f in diff.files:
        parts = PurePosixPath(f.path).parts
        if _INFRA_NAME.match(parts[-1]) or (
            {p.lower() for p in parts[:-1]} & _INFRA_DIRS and f.path.endswith((".yml", ".yaml"))
        ):
            out.append(
                _finding(
                    "config.infra_changed",
                    Category.CONFIGURATION,
                    f"Infrastructure or environment configuration {f.status}: {parts[-1]}",
                    "Container, infrastructure or environment configuration changes affect how "
                    "the service is built and deployed.",
                    f.path,
                    [],
                    0.15,
                    f"{f.path} was {f.status}.",
                )
            )
    return out


def detect_change_size(diff: DiffSummary) -> list[Finding]:
    changed = sum(f.additions + f.deletions for f in diff.files if not f.is_generated)
    if changed <= 500:
        return []
    weight = 0.30 if changed > 1500 else 0.15
    return [
        _finding(
            "change.large",
            Category.CHANGE_SIZE,
            f"Large change: {changed} lines",
            "Large PRs are harder to review thoroughly; consider splitting it.",
            None,
            [],
            weight,
            f"{changed} changed lines across {len(diff.files)} files (generated files excluded).",
        )
    ]


def run_heuristics(diff: DiffSummary, head_texts: dict[str, str]) -> list[Finding]:
    return [
        *detect_tampering(diff, head_texts),
        *detect_ci(diff, head_texts),
        *detect_config(diff),
        *detect_change_size(diff),
    ]
