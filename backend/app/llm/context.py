"""Budgeted context packing (architecture section 9). Pure: no I/O.

Priority: PR text and changed-file table, findings, dependency changes, blast radius, then
line-numbered excerpts (sensitive files, finding locations, interface changes, stale readers).
Every untrusted block is wrapped in <untrusted_repository_content>. The exact excerpt lines sent
are returned so the validator can check citations against what the model actually saw.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.llm.provider import schema_text
from app.schemas.ai import AIAnalysis
from app.schemas.deps import DependencyChange
from app.schemas.enums import ReviewStatus
from app.schemas.findings import Finding
from app.schemas.pr import DiffSummary, PRMetadata
from app.schemas.repo import BlastRadius

CHARS_PER_TOKEN = 4
CONTEXT_LINES = 3
MAX_LINES_PER_FILE = 160
MAX_LINE_CHARS = 300
_TAG = "untrusted_repository_content"


@dataclass
class ValidationContext:
    finding_ids: set[str] = field(default_factory=set)
    packages: set[str] = field(default_factory=set)  # "npm:name"
    file_paths: set[str] = field(default_factory=set)  # changed files and blast-radius nodes
    excerpts: dict[str, dict[int, str]] = field(default_factory=dict)  # exactly what was sent
    vulnerability_ids: set[str] = field(default_factory=set)


@dataclass
class LLMContext:
    user: str
    validation: ValidationContext
    truncated: bool = False
    sections: list[str] = field(default_factory=list)


def _neutralise(text: str) -> str:
    return text.replace(f"</{_TAG}", f"<\\/{_TAG}").replace(f"<{_TAG}", f"<\\{_TAG}")


def wrap(block_id: str, text: str) -> str:
    return f'<{_TAG} id="{block_id}">\n{_neutralise(text)}\n</{_TAG}>'


def _finding_line(f: Finding) -> str:
    loc = f.file_path or (f"{f.package_ecosystem}:{f.package_name}" if f.package_name else "-")
    if f.line_start:
        loc += f":{f.line_start}"
    status = "" if f.review_status == ReviewStatus.UNREVIEWED else f" review={f.review_status}"
    return (
        f"{f.display_id} [{f.provenance}] {f.severity}/{f.confidence} {f.category} "
        f"rule={f.rule_id} at {loc} ({f.introduced}){status} :: {f.title}"
    )


def _dep_line(c: DependencyChange) -> str:
    signals = "; ".join(
        f"{s.signal_id}{' (simulated)' if s.simulated else ''}: {s.evidence[:160]}"
        for s in c.signals
    )
    importers = ", ".join(c.importers[:8]) or "none found"
    return (
        f"{c.key} {c.change_type} {c.old_version or '-'} -> {c.new_version or '-'} "
        f"(direct={c.is_direct}, dev={c.is_dev}, risk={c.package_risk:.2f}) "
        f"imported by: {importers}. Signals: {signals or 'none'}"
    )


def _blast_text(br: BlastRadius) -> str:
    rows = [f"Changed symbols: {', '.join(s.name for s in br.changed_symbols[:20]) or 'none'}"]
    for s in br.stale_dependents[:15]:
        rows.append(
            f"STALE {s.path} imports {s.imports_from} and still uses {', '.join(s.symbols)} "
            f"at lines {s.lines[:10]} (test={s.is_test}, sensitive={s.sensitive_categories})"
        )
    rows.append(f"Dependents of changed files: {len(br.dependents)}")
    rows.extend(
        f"TEST {t.path} for {t.for_file}: {'updated' if t.updated else 'NOT updated'}"
        for t in br.related_tests[:15]
    )
    if br.untested_changes:
        rows.append(
            f"Changed files without related test changes: {', '.join(br.untested_changes[:15])}"
        )
    rows.extend(f"SENSITIVE {s.path}: {', '.join(s.categories)}" for s in br.sensitive_files[:15])
    return "\n".join(rows)


def _ranges(lines: list[int], total: int) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for n in sorted(set(lines)):
        lo, hi = max(1, n - CONTEXT_LINES), min(total, n + CONTEXT_LINES)
        if spans and lo <= spans[-1][1] + 1:
            spans[-1] = (spans[-1][0], max(spans[-1][1], hi))
        else:
            spans.append((lo, hi))
    return spans


def excerpt(text: str, focus_lines: list[int]) -> dict[int, str]:
    source = text.splitlines()
    picked: dict[int, str] = {}
    for lo, hi in _ranges(focus_lines, len(source)):
        for n in range(lo, hi + 1):
            if len(picked) >= MAX_LINES_PER_FILE:
                return picked
            picked[n] = source[n - 1][:MAX_LINE_CHARS]
    return picked


def render_excerpt(path: str, lines: dict[int, str]) -> str:
    body = "\n".join(f"{n:>5}| {lines[n]}" for n in sorted(lines))
    return wrap(f"file:{path}", f"FILE {path}\n{body}")


def _focus_plan(
    diff: DiffSummary, findings: list[Finding], br: BlastRadius | None
) -> list[tuple[str, list[int]]]:
    """(path, lines) in priority order; paths may repeat and are merged."""
    added = {p: [n for h in hunks for n in h.added_lines] for p, hunks in diff.hunks.items()}
    by_file: dict[str, list[int]] = {}
    for f in findings:
        if f.file_path and f.line_start:
            by_file.setdefault(f.file_path, []).append(f.line_start)
    changed = [f for f in diff.files if f.status != "removed" and not f.is_generated]
    plan: list[tuple[str, list[int]]] = []
    plan += [(f.path, added.get(f.path, []) + by_file.get(f.path, [])) for f in changed
             if f.sensitive_categories]  # fmt: skip
    plan += [(p, lines) for p, lines in by_file.items()]
    if br:
        interface = {s.file_path for s in br.changed_symbols}
        plan += [(p, added.get(p, [])) for p in sorted(interface)]
        plan += [(s.path, s.lines) for s in br.stale_dependents]
    plan += [(f.path, added.get(f.path, [])) for f in changed]
    return [(p, lines) for p, lines in plan if lines]


def build_context(
    *,
    pr: PRMetadata,
    diff: DiffSummary,
    findings: list[Finding],
    dependency_changes: list[DependencyChange],
    blast_radius: BlastRadius | None,
    texts: dict[str, str],
    budget_tokens: int,
) -> LLMContext:
    budget = budget_tokens * CHARS_PER_TOKEN
    validation = ValidationContext(
        finding_ids={f.display_id for f in findings},
        packages={c.key for c in dependency_changes},
        file_paths={f.path for f in diff.files},
        vulnerability_ids={
            i.upper() for f in findings for i in (f.vulnerability_id, f.rule_id) if i
        },
    )
    if blast_radius:
        validation.file_paths |= {d.path for d in blast_radius.dependents}
        validation.file_paths |= {s.path for s in blast_radius.stale_dependents}

    table = "\n".join(
        f"{f.status:<8} +{f.additions}/-{f.deletions} {f.path}"
        + (f" [sensitive: {', '.join(f.sensitive_categories)}]" if f.sensitive_categories else "")
        for f in diff.files[:200]
    )
    head = [
        "Review this pull request. Output JSON matching this schema:",
        schema_text(AIAnalysis),
        wrap(
            "pr",
            f"Title: {pr.title[:300]}\nAuthor: {pr.author or '-'}\n"
            f"Description:\n{(pr.body or '')[:2000]}",
        ),
        wrap("changed_files", f"{len(diff.files)} changed file(s):\n{table}"),
        "Deterministic findings (cite them by id):",
        wrap("findings", "\n".join(_finding_line(f) for f in findings[:150]) or "none"),
        "Dependency changes (cite them by key):",
        wrap("dependencies", "\n".join(_dep_line(c) for c in dependency_changes[:30]) or "none"),
    ]
    if blast_radius:
        head += ["Blast radius (import-level):", wrap("blast_radius", _blast_text(blast_radius))]
    head.append("Line-numbered excerpts (cite file_path + line numbers from these only):")
    user = "\n\n".join(head)
    truncated = len(user) > budget
    user = user[:budget]

    merged: dict[str, list[int]] = {}
    for path, lines in _focus_plan(diff, findings, blast_radius):
        merged.setdefault(path, []).extend(lines)
    blocks: list[str] = []
    used = len(user)
    for path, lines in merged.items():
        text = texts.get(path)
        if text is None:
            continue
        picked = excerpt(text, lines)
        if not picked:
            continue
        block = render_excerpt(path, picked)
        if used + len(block) + 2 > budget:
            truncated = True
            continue
        blocks.append(block)
        used += len(block) + 2
        validation.excerpts[path] = picked
    if not blocks:
        blocks.append("(no excerpts available)")
    return LLMContext(
        user=user + "\n\n" + "\n\n".join(blocks),
        validation=validation,
        truncated=truncated,
        sections=list(validation.excerpts),
    )
