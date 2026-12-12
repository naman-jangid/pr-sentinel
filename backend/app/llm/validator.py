"""Deterministic evidence validation for AI output (SPEC section 10). Pure: no I/O.

Every citation is checked against the analysis state and the exact excerpt lines sent to the
model. Invalid references are dropped; an insight with no valid reference left, or one that
mentions a vulnerability id absent from scanner output, is rejected. Rejected insights are kept
for evaluation and counted in the report, never shown as findings.
"""

from __future__ import annotations

import re

from app.llm.context import ValidationContext
from app.schemas.ai import AIAnalysis, AIEvidence, AIInsight, ValidatedInsight

VULN_ID_RE = re.compile(
    r"\b(CVE-\d{4}-\d{4,}|GHSA(?:-[0-9a-z]{4}){3}|PYSEC-\d{4}-\d+|MAL-\d{4}-\d+|OSV-\d{4}-\d+)\b",
    re.IGNORECASE,
)
_WS = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _WS.sub(" ", text).strip()


def _resolve_package(ref: str, packages: set[str]) -> bool:
    if ref in packages:
        return True
    matches = [p for p in packages if p.split(":", 1)[-1] == ref]
    return len(matches) == 1


def check_evidence(ev: AIEvidence, ctx: ValidationContext) -> list[str]:
    """Problems with one evidence item; empty means valid."""
    problems: list[str] = []
    if not any((ev.finding_id, ev.file_path, ev.package)):
        return ["evidence cites nothing"]
    if ev.finding_id is not None and ev.finding_id not in ctx.finding_ids:
        problems.append(f"unknown finding id {ev.finding_id}")
    if ev.package is not None and not _resolve_package(ev.package, ctx.packages):
        problems.append(f"unknown package {ev.package}")
    if ev.file_path is not None:
        if ev.file_path not in ctx.file_paths and ev.file_path not in ctx.excerpts:
            problems.append(f"unknown file {ev.file_path}")
        elif ev.line_start is not None or ev.quote is not None:
            problems.extend(_check_lines(ev, ctx))
    elif ev.line_start is not None or ev.quote is not None:
        problems.append("line numbers or quote without a file")
    return problems


def _check_lines(ev: AIEvidence, ctx: ValidationContext) -> list[str]:
    sent = ctx.excerpts.get(ev.file_path or "")
    if sent is None:
        return [f"no excerpt of {ev.file_path} was provided"]
    if ev.line_start is None:
        return ["quote without line numbers"]
    end = ev.line_end if ev.line_end is not None else ev.line_start
    if end < ev.line_start or end - ev.line_start > 200:
        return ["invalid line range"]
    lines = range(ev.line_start, end + 1)
    if any(n not in sent for n in lines):
        return [f"lines {ev.line_start}-{end} of {ev.file_path} were not in the excerpt"]
    if ev.quote is not None:
        quote = _norm(ev.quote)
        if not quote or quote not in _norm(" ".join(sent[n] for n in lines)):
            return [f"quote does not match {ev.file_path}:{ev.line_start}-{end}"]
    return []


def unknown_vulnerability_ids(insight: AIInsight, ctx: ValidationContext) -> list[str]:
    text = " ".join([insight.title, insight.explanation, *insight.reviewer_questions])
    return sorted({m.upper() for m in VULN_ID_RE.findall(text)} - ctx.vulnerability_ids)


def validate(analysis: AIAnalysis, ctx: ValidationContext) -> tuple[list[ValidatedInsight], int]:
    results: list[ValidatedInsight] = []
    for index, insight in enumerate(analysis.insights, start=1):
        kept: list[AIEvidence] = []
        reasons: list[str] = []
        for ev in insight.evidence:
            problems = check_evidence(ev, ctx)
            if problems:
                reasons.extend(problems)
            else:
                kept.append(ev)
        invented = unknown_vulnerability_ids(insight, ctx)
        if invented:
            reasons.append(f"mentions advisory ids not in scanner output: {', '.join(invented)}")
        rejected = bool(invented) or not kept
        results.append(
            ValidatedInsight(
                **insight.model_dump(exclude={"evidence"}),
                evidence=kept or insight.evidence,
                id=f"AI{index}",
                status="rejected" if rejected else "validated",
                rejection_reasons=reasons if rejected else [],
                dropped_references=len(insight.evidence) - len(kept),
            )
        )
    return results, sum(1 for r in results if r.status == "rejected")
