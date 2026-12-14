"""Workflow node implementations. Each returns a NodeResult; tracking is applied in graph.py."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Any

from sqlalchemy import update

from app.analysis.blast_radius import compute_blast_radius
from app.analysis.dependencies import (
    SUPPORTED_NAMES,
    diff_dependencies,
    is_supported_dependency_file,
    is_unsupported_dependency_file,
)
from app.analysis.heuristics import run_heuristics
from app.analysis.sensitive_paths import load_categories
from app.analysis.supply_chain import (
    dedupe_signals,
    guarddog_signals,
    load_signal_rules,
    metadata_signals,
    package_risk,
)
from app.core.config import Settings
from app.core.http import SafeHttpClient
from app.core.logging import get_logger
from app.ingestion.errors import IngestionError
from app.ingestion.fixture import load_scenario, load_scenario_dir, materialize_fixture
from app.ingestion.github import GitHubClient
from app.ingestion.sources import load_files, load_sources
from app.ingestion.workspace import (
    UnsafePathError,
    create_workspace,
    fetch_github_pr,
    finalize_workspace,
    safe_join,
)
from app.llm.context import build_context
from app.llm.prompts import PROMPT_VERSION, RETRY_SUFFIX, SYSTEM_PROMPT
from app.llm.provider import LLMError, LLMProvider, LLMSchemaError
from app.llm.validator import validate
from app.models import Analysis
from app.persistence.db import Database
from app.persistence.results import save_results
from app.risk_engine.correlate import (
    attach_reach,
    importers_for,
    repo_findings,
    risk_groups,
    supply_chain_findings,
)
from app.risk_engine.escalation import apply_ai_escalation, escalating_insights
from app.risk_engine.explain import build_summary
from app.risk_engine.normalize import normalize
from app.risk_engine.policy import Policy
from app.risk_engine.score import (
    CAP_BLAST_RADIUS,
    CAP_CICD,
    CAP_DEPENDENCY_VULNS,
    CAP_REACHABILITY,
    CAP_SAST,
    CAP_SECRETS,
    CAP_SUPPLY_CHAIN,
    ScoringInput,
    assess,
)
from app.rules import RULES_DIR
from app.scanners import gitleaks, guarddog, osv, semgrep
from app.scanners.registry import fetch_metadata, load_fixture_registry
from app.scanners.versions import get_scanner_versions
from app.schemas.ai import AIAnalysis, AIResult, TokenUsage
from app.schemas.deps import DependencyChange, PackageMetadata, PackageSignal
from app.schemas.enums import AIMode, AIStatus, ScannerName, ScannerStatus, SourceType, StepStatus
from app.schemas.findings import Finding, ScannerRun
from app.schemas.health import ScannerCheck
from app.schemas.pr import PRMetadata
from app.schemas.repo import BlastRadius, SensitiveCategory
from app.workflow.state import AnalysisState
from app.workflow.tracking import NodeResult

log = get_logger(__name__)
_MAX_DEP_FILE_BYTES = 10 * 1024 * 1024
_MAX_TEXT_BYTES = 1024 * 1024
_MAX_TEXT_FILES = 300
_MAX_METADATA_PACKAGES = 15


@dataclass
class WorkflowDeps:
    settings: Settings
    db: Database
    github: GitHubClient
    policy: Policy
    registry_http: SafeHttpClient
    llm: LLMProvider | None = None


def _version(versions: Mapping[Any, ScannerCheck], name: str) -> str | None:
    check = versions.get(name)
    return check.version if check else None


@lru_cache
def sensitive_categories() -> list[SensitiveCategory]:
    return load_categories((RULES_DIR / "sensitive_paths.yaml").read_text(encoding="utf-8"))


def _read_text(root: Path, rel: str, max_bytes: int) -> str | None:
    try:
        path = safe_join(root, rel)
        if not path.is_file() or path.is_symlink() or path.stat().st_size > max_bytes:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError, UnsafePathError:
        return None


def _scanner_result(run: ScannerRun, findings: list[Finding], capability: str) -> NodeResult:
    ok = run.status == ScannerStatus.SUCCEEDED
    not_applicable = run.status == ScannerStatus.SKIPPED and not run.applicable
    step = (
        StepStatus.SUCCEEDED if ok else StepStatus.SKIPPED if not_applicable else StepStatus.FAILED
    )
    message = f"{len(findings)} finding(s)" if ok else run.reason
    if ok and run.reason:
        message = f"{message}; {run.reason}"
    return NodeResult(
        update={
            "scanner_runs": [run],
            "raw_findings": findings,
            "capabilities": [capability] if ok or not_applicable else [],
        },
        status=step,
        message=message,
    )


def _packages_to_inspect(state: AnalysisState, limit: int) -> list[DependencyChange]:
    changes = [c for c in state.get("dependency_changes", []) if c.change_type != "removed"]
    changes.sort(key=lambda c: (not c.is_direct, c.is_dev, c.name))
    return changes[:limit]


def enrich_dependencies(
    changes: list[DependencyChange],
    metadata: dict[str, PackageMetadata],
    gd_signals: dict[str, list[PackageSignal]],
    br: BlastRadius | None,
    now: datetime,
) -> list[DependencyChange]:
    rules = load_signal_rules()
    out = []
    for c in changes:
        meta = metadata.get(c.key)
        signals = dedupe_signals(
            [*(metadata_signals(meta, now, rules) if meta else []), *gd_signals.get(c.key, [])]
        )
        out.append(
            c.model_copy(
                update={
                    "metadata": meta,
                    "signals": signals,
                    "importers": importers_for(br, c) if br else [],
                    "package_risk": round(package_risk(signals), 4),
                }
            )
        )
    return out


class Nodes:
    def __init__(self, deps: WorkflowDeps) -> None:
        self.deps = deps

    async def _save_pr(self, state: AnalysisState, pr: PRMetadata) -> None:
        async with self.deps.db.sessionmaker() as session:
            await session.execute(
                update(Analysis)
                .where(Analysis.id == state["request"].analysis_id)
                .values(
                    pr_metadata=pr.model_dump(mode="json"),
                    owner=pr.owner if pr.source == "github" else None,
                    repo=pr.repo if pr.source == "github" else None,
                    base_sha=pr.base_sha or None,
                    head_sha=pr.head_sha or None,
                )
            )
            await session.commit()

    async def ingest_pr(self, state: AnalysisState) -> NodeResult:
        request = state["request"]
        settings = self.deps.settings
        if request.source_type == SourceType.FIXTURE:
            scenario = load_scenario(settings.fixtures_root, request.scenario_key or "")
            pr = PRMetadata(
                owner="fixtures",
                repo=scenario.key,
                number=1,
                url=f"fixture://{scenario.key}",
                title=scenario.pr.title,
                body=scenario.pr.body,
                author=scenario.pr.author,
                state="open",
                base_ref=scenario.pr.base_ref,
                head_ref=scenario.pr.head_ref,
                base_sha="",
                head_sha="",
                labels=scenario.pr.labels,
                source="fixture",
            )
            await self._save_pr(state, pr)
            return NodeResult(
                update={"pr": pr, "simulated": scenario.simulated},
                message=f"Synthetic scenario '{scenario.key}'",
            )
        if request.pr_ref is None:
            raise IngestionError("invalid_request", "missing pull request reference")
        pr = await self.deps.github.get_pull_request(request.pr_ref, settings.max_repo_size_mb)
        if pr.changed_files_count and pr.changed_files_count > settings.max_changed_files:
            raise IngestionError(
                "pr_too_large",
                f"{pr.changed_files_count} changed files exceeds the limit of "
                f"{settings.max_changed_files}",
            )
        await self._save_pr(state, pr)
        return NodeResult(update={"pr": pr}, message=f"{pr.owner}/{pr.repo}#{pr.number}")

    async def prepare_workspace(self, state: AnalysisState) -> NodeResult:
        request, settings = state["request"], self.deps.settings
        dirs = create_workspace(settings, request.analysis_id)
        pr = state["pr"]
        limitations: list[str] = []
        if request.source_type == SourceType.FIXTURE:
            scenario = load_scenario(settings.fixtures_root, request.scenario_key or "")
            pr = await materialize_fixture(settings.fixtures_root, scenario, dirs)
        else:
            fetched_head = await fetch_github_pr(dirs, pr)
            if fetched_head != pr.head_sha:
                limitations.append(
                    f"The PR was updated during analysis; the analysed head is {fetched_head[:12]}."
                )
                pr = pr.model_copy(update={"head_sha": fetched_head})
        await self._save_pr(state, pr)
        return NodeResult(update={"dirs": dirs, "pr": pr, "limitations": limitations})

    async def analyze_diff(self, state: AnalysisState) -> NodeResult:
        workspace, diff = await finalize_workspace(state["dirs"], self.deps.settings)
        message = f"{len(diff.files)} files, +{diff.total_additions}/-{diff.total_deletions}"
        return NodeResult(
            update={"workspace": workspace, "diff": diff, "limitations": list(diff.limitations)},
            message=message,
        )

    async def run_gitleaks(self, state: AnalysisState) -> NodeResult:
        versions = await get_scanner_versions()
        run, findings = await gitleaks.scan(state["workspace"], _version(versions, "gitleaks"))
        succeeded = run.status == ScannerStatus.SUCCEEDED
        return NodeResult(
            update={
                "scanner_runs": [run],
                "raw_findings": findings,
                "capabilities": [CAP_SECRETS] if succeeded else [],
            },
            status=StepStatus.SUCCEEDED if succeeded else StepStatus.FAILED,
            message=f"{len(findings)} finding(s)" if succeeded else run.reason,
        )

    # --- Scanners --------------------------------------------------------------------------
    async def run_semgrep(self, state: AnalysisState) -> NodeResult:
        versions = await get_scanner_versions()
        run, findings = await semgrep.scan(
            state["workspace"],
            state["diff"],
            self.deps.settings.semgrep_rules_dir,
            _version(versions, "semgrep"),
        )
        return _scanner_result(run, findings, CAP_SAST)

    async def run_osv(self, state: AnalysisState) -> NodeResult:
        versions = await get_scanner_versions()
        run, findings = await osv.scan(
            state["workspace"], state["diff"], _version(versions, "osv_scanner")
        )
        return _scanner_result(run, findings, CAP_DEPENDENCY_VULNS)

    # --- Dependency intelligence -------------------------------------------------------------
    async def analyze_dependency_changes(self, state: AnalysisState) -> NodeResult:
        diff, ws = state["diff"], state["workspace"]
        dep_files = [f for f in diff.files if is_supported_dependency_file(f.path)]
        notes = [
            f"{f.path}: dependency diff for this file type is not supported yet"
            for f in diff.files
            if is_unsupported_dependency_file(f.path)
        ]
        if not dep_files:
            return NodeResult(
                update={"dependency_changes": [], "not_analysed": notes},
                status=StepStatus.SKIPPED,
                message="No supported dependency manifests or lockfiles changed",
            )
        changed = {f.path: f for f in dep_files}
        candidates = set(changed)
        for directory in {str(PurePosixPath(f.path).parent) for f in dep_files}:
            for name in SUPPORTED_NAMES:
                candidates.add(name if directory == "." else f"{directory}/{name}")
        head_files: dict[str, str] = {}
        base_files: dict[str, str] = {}
        for path in sorted(candidates):
            head_text = _read_text(ws.repo_dir, path, _MAX_DEP_FILE_BYTES)
            info = changed.get(path)
            if info is None:  # unchanged sibling: identical at base and head
                if head_text is not None:
                    head_files[path] = base_files[path] = head_text
                continue
            if head_text is not None and info.status != "removed":
                head_files[path] = head_text
            if info.status != "added":
                base_text = _read_text(ws.base_dir, info.previous_path or path, _MAX_DEP_FILE_BYTES)
                if base_text is not None:
                    base_files[path] = base_text
        changes, parse_notes = diff_dependencies(base_files, head_files)
        summary = ", ".join(f"{c.name} ({c.change_type})" for c in changes[:5])
        return NodeResult(
            update={"dependency_changes": changes, "not_analysed": [*notes, *parse_notes]},
            message=f"{len(changes)} dependency change(s)" + (f": {summary}" if summary else ""),
        )

    async def fetch_package_metadata(self, state: AnalysisState) -> NodeResult:
        changes = _packages_to_inspect(state, _MAX_METADATA_PACKAGES)
        if not changes:
            run = ScannerRun(
                scanner=ScannerName.REGISTRY_METADATA,
                status=ScannerStatus.SKIPPED,
                applicable=False,
                reason="No added or changed packages",
            )
            return NodeResult(
                update={"scanner_runs": [run], "capabilities": [CAP_SUPPLY_CHAIN]},
                status=StepStatus.SKIPPED,
                message=run.reason,
            )
        started, t0 = datetime.now(UTC), time.monotonic()
        metadata: dict[str, PackageMetadata] = {}
        scenario_dir = self._scenario_dir(state)
        if scenario_dir is not None:  # fixtures never touch a real registry
            fixture = load_fixture_registry(scenario_dir, started)
            for c in changes:
                metadata[c.key] = fixture.get(c.key) or PackageMetadata(
                    source="fixture", status="not_found", error="not in fixture registry.json"
                )
        else:
            for c in changes:
                metadata[c.key] = await fetch_metadata(self.deps.registry_http, c)
        failed = [k for k, m in metadata.items() if m.status == "failed"]
        ok = [k for k, m in metadata.items() if m.status == "ok"]
        status = ScannerStatus.SUCCEEDED if ok or not failed else ScannerStatus.FAILED
        reason = f"metadata unavailable for {', '.join(failed)}" if failed else None
        run = ScannerRun(
            scanner=ScannerName.REGISTRY_METADATA,
            status=status,
            started_at=started,
            duration_ms=int((time.monotonic() - t0) * 1000),
            targets_count=len(changes),
            findings_count=0,
            reason=reason,
            tool_version="fixture registry.json (simulated)"
            if scenario_dir
            else "npm/PyPI JSON API",
        )
        return NodeResult(
            update={
                "scanner_runs": [run],
                "package_metadata": metadata,
                "capabilities": [CAP_SUPPLY_CHAIN] if status == ScannerStatus.SUCCEEDED else [],
            },
            status=StepStatus.SUCCEEDED if status == ScannerStatus.SUCCEEDED else StepStatus.FAILED,
            message=f"{len(ok)} of {len(changes)} package(s) resolved"
            + (f"; {reason}" if reason else ""),
        )

    async def run_guarddog(self, state: AnalysisState) -> NodeResult:
        changes = _packages_to_inspect(state, guarddog.MAX_PACKAGES)
        versions = await get_scanner_versions()
        version = _version(versions, "guarddog")
        if not changes:
            run = ScannerRun(
                scanner=ScannerName.GUARDDOG,
                status=ScannerStatus.SKIPPED,
                applicable=False,
                tool_version=version,
                reason="No added or changed packages",
            )
            return NodeResult(
                update={"scanner_runs": [run]}, status=StepStatus.SKIPPED, message=run.reason
            )
        started, t0 = datetime.now(UTC), time.monotonic()
        scenario_dir = self._scenario_dir(state)
        rules = load_signal_rules()
        signals: dict[str, list[PackageSignal]] = {}
        failures: list[str] = []
        skipped: list[str] = []
        for c in changes:
            local = None
            if scenario_dir is not None:
                candidate = scenario_dir / "packages" / c.name.replace("/", "__")
                if not candidate.is_dir():
                    skipped.append(c.name)  # fixtures never download real packages
                    continue
                local = candidate
            try:
                results = await guarddog.scan_package(c, state["workspace"].out_dir, local)
            except guarddog.GuardDogError as exc:
                failures.append(f"{c.name}: {exc}")
                continue
            signals[c.key] = guarddog_signals(results, rules, simulated=scenario_dir is not None)
        scanned = len(changes) - len(failures) - len(skipped)
        status = ScannerStatus.SUCCEEDED if scanned or not failures else ScannerStatus.FAILED
        reason_parts = []
        if failures:
            reason_parts.append("could not scan " + "; ".join(failures)[:400])
        if skipped:
            reason_parts.append(f"no local package source for {', '.join(skipped)} (fixture)")
        count = sum(len(v) for v in signals.values())
        run = ScannerRun(
            scanner=ScannerName.GUARDDOG,
            status=status,
            tool_version=version,
            started_at=started,
            duration_ms=int((time.monotonic() - t0) * 1000),
            targets_count=len(changes),
            findings_count=count,
            reason="; ".join(reason_parts) or None,
        )
        gaps = (
            [f"GuardDog: {failure}" for failure in failures]
            if status == ScannerStatus.SUCCEEDED
            else []
        )
        return NodeResult(
            update={
                "scanner_runs": [run],
                "guarddog_signals": signals,
                "not_analysed": gaps,
                "capabilities": [CAP_SUPPLY_CHAIN] if status == ScannerStatus.SUCCEEDED else [],
            },
            status=StepStatus.SUCCEEDED if status == ScannerStatus.SUCCEEDED else StepStatus.FAILED,
            message=f"{scanned} package(s) scanned, {count} signal(s)"
            + (f"; {run.reason}" if run.reason else ""),
        )

    # --- Repository intelligence -------------------------------------------------------------
    async def build_import_graph(self, state: AnalysisState) -> NodeResult:
        settings, ws, diff = self.deps.settings, state["workspace"], state["diff"]
        head, truncated = load_sources(ws.repo_dir, settings.max_graph_files)
        base_paths = [f.previous_path or f.path for f in diff.files if f.status != "added"]
        base = load_files(ws.base_dir, base_paths)
        limitations = (
            [f"The import graph was truncated at {settings.max_graph_files} files."]
            if truncated
            else []
        )
        return NodeResult(
            update={"head_sources": head, "base_sources": base, "limitations": limitations},
            message=f"{len(head)} source file(s) loaded" + (" (truncated)" if truncated else ""),
        )

    async def calculate_blast_radius(self, state: AnalysisState) -> NodeResult:
        diff = state["diff"]
        br = compute_blast_radius(
            state.get("head_sources", []),
            state.get("base_sources", []),
            diff.files,
            sensitive_categories(),
            max_depth=self.deps.policy.blast_radius.max_depth,
            max_files=self.deps.settings.max_graph_files,
        )
        by_path = {sf.path: sf.categories for sf in br.sensitive_files}
        diff = diff.model_copy(
            update={
                "files": [
                    f.model_copy(update={"sensitive_categories": by_path.get(f.path, [])})
                    for f in diff.files
                ]
            }
        )
        notes = []
        if br.graph_stats.parse_failures:
            notes.append(
                f"{br.graph_stats.parse_failures} source file(s) could not be parsed for imports."
            )
        return NodeResult(
            update={
                "blast_radius": br,
                "diff": diff,
                "limitations": notes,
                "capabilities": [CAP_BLAST_RADIUS, CAP_REACHABILITY],
            },
            message=(
                f"{len(br.dependents)} dependent(s), {len(br.stale_dependents)} stale, "
                f"{len(br.untested_changes)} untested change(s)"
            ),
        )

    # --- Correlation and scoring -------------------------------------------------------------
    async def correlate_findings(self, state: AnalysisState) -> NodeResult:
        diff, ws = state["diff"], state["workspace"]
        br = state.get("blast_radius")
        categories = sensitive_categories()
        head_texts = {
            f.path: text
            for f in diff.files[:_MAX_TEXT_FILES]
            if f.status != "removed"
            and not f.is_binary
            and (text := _read_text(ws.repo_dir, f.path, _MAX_TEXT_BYTES)) is not None
        }
        changes = enrich_dependencies(
            state.get("dependency_changes", []),
            state.get("package_metadata", {}),
            state.get("guarddog_signals", {}),
            br,
            datetime.now(UTC),
        )
        raw = [
            *state.get("raw_findings", []),
            *run_heuristics(diff, head_texts),
            *supply_chain_findings(changes),
            *(repo_findings(br, categories) if br else []),
        ]
        findings = normalize(attach_reach(raw, br, changes, categories))
        groups = risk_groups(findings, br)
        membership: dict[str, list[str]] = {}
        for group in groups:
            for fid in group.finding_ids:
                membership.setdefault(fid, []).append(group.id)
        findings = [
            f.model_copy(update={"risk_group_ids": membership.get(f.display_id, [])})
            for f in findings
        ]
        return NodeResult(
            update={
                "findings": findings,
                "risk_groups": groups,
                "dependency_changes": changes,
                "capabilities": [CAP_CICD],
            },
            message=f"{len(findings)} finding(s) in {len(groups)} risk group(s)",
        )

    async def calculate_risk_score(self, state: AnalysisState) -> NodeResult:
        assessment = assess(
            ScoringInput(
                findings=state.get("findings", []),
                scanner_runs=state.get("scanner_runs", []),
                capabilities=set(state.get("capabilities", [])),
                not_analysed=state.get("not_analysed", []),
                blast_radius=state.get("blast_radius"),
            ),
            self.deps.policy,
        )
        summary = build_summary(assessment, state.get("findings", []), state.get("diff"))
        ai_status, ai_skip_reason = self.decide_ai(state)
        return NodeResult(
            update={
                "assessment": assessment,
                "summary": summary,
                "ai_status": ai_status,
                "ai_skip_reason": ai_skip_reason,
            },
            message=f"{assessment.final_verdict.value} (score {assessment.display_score})",
        )

    def _scenario_dir(self, state: AnalysisState) -> Path | None:
        request = state["request"]
        if request.source_type != SourceType.FIXTURE or not request.scenario_key:
            return None
        return load_scenario_dir(self.deps.settings.fixtures_root, request.scenario_key)

    # --- AI (T8) ---------------------------------------------------------------------------
    def decide_ai(self, state: AnalysisState) -> tuple[AIStatus, str | None]:
        """Route: AI runs only when allowed, configured and there is something to reason about."""
        mode = state["request"].ai_mode
        if mode == AIMode.NEVER:
            return AIStatus.SKIPPED, "disabled_by_request"
        if self.deps.policy.ai.mode == AIMode.NEVER:
            return AIStatus.SKIPPED, "disabled_by_policy"
        if self.deps.llm is None:
            return AIStatus.SKIPPED, "not_configured"
        if AIMode.ALWAYS in (mode, self.deps.policy.ai.mode):
            return AIStatus.NOT_REQUESTED, None  # pending: the AI nodes set the outcome
        br = state.get("blast_radius")
        has_signal = (
            bool(state.get("findings"))
            or bool(state.get("dependency_changes"))
            or bool(br and (br.stale_dependents or br.sensitive_files or br.dependents))
        )
        if not has_signal:
            return AIStatus.SKIPPED, "low_signal"
        return AIStatus.NOT_REQUESTED, None

    async def contextual_llm_analysis(self, state: AnalysisState) -> NodeResult:
        llm = self.deps.llm
        if llm is None:  # routing prevents this; keep the result honest anyway
            return NodeResult(
                update={"ai_status": AIStatus.SKIPPED, "ai_skip_reason": "not_configured"},
                status=StepStatus.SKIPPED,
                message="AI not configured",
            )
        ws, diff = state["workspace"], state["diff"]
        br = state.get("blast_radius")
        paths = {f.path for f in diff.files if f.status != "removed"}
        if br:
            paths |= {s.path for s in br.stale_dependents}
        texts = {
            p: text
            for p in sorted(paths)[:_MAX_TEXT_FILES]
            if (text := _read_text(ws.repo_dir, p, _MAX_TEXT_BYTES)) is not None
        }
        ctx = build_context(
            pr=state["pr"],
            diff=diff,
            findings=state.get("findings", []),
            dependency_changes=state.get("dependency_changes", []),
            blast_radius=br,
            texts=texts,
            budget_tokens=self.deps.settings.llm_input_budget_tokens,
        )
        usage = TokenUsage()
        budget_s = self.deps.settings.llm_total_budget_s
        try:
            try:
                async with asyncio.timeout(budget_s):
                    try:
                        raw, usage = await llm.generate_structured(
                            SYSTEM_PROMPT, ctx.user, AIAnalysis
                        )
                    except LLMSchemaError as exc:
                        first = exc.usage
                        retry_user = ctx.user + RETRY_SUFFIX.format(error=exc.message[:1500])
                        raw, usage = await llm.generate_structured(
                            SYSTEM_PROMPT, retry_user, AIAnalysis
                        )
                        usage = TokenUsage(
                            input=(usage.input or 0) + (first.input or 0),
                            output=(usage.output or 0) + (first.output or 0),
                        )
            except TimeoutError as exc:
                raise LLMError("budget_exceeded", f"AI step exceeded {budget_s:.0f}s") from exc
        except LLMError as exc:
            log.warning("llm_failed", code=exc.code)
            return NodeResult(
                update={
                    "ai_status": AIStatus.FAILED,
                    "ai_error": f"{exc.code}: {exc.message}"[:500],
                },
                status=StepStatus.FAILED,
                message=f"AI call failed ({exc.code}); the verdict stays deterministic",
            )
        return NodeResult(
            update={"ai_raw": raw, "ai_context": ctx, "ai_usage": usage},
            message=f"{len(raw.insights)} insight(s) proposed by {llm.model}",
        )

    async def validate_evidence(self, state: AnalysisState) -> NodeResult:
        raw, ctx = state.get("ai_raw"), state.get("ai_context")
        if raw is None or ctx is None or self.deps.llm is None:
            return NodeResult(status=StepStatus.SKIPPED, message="No AI output to validate")
        insights, rejected = validate(raw, ctx.validation)
        assessment = apply_ai_escalation(state["assessment"], insights, self.deps.policy)
        drivers = escalating_insights(insights) if assessment.ai_adjusted_verdict else []
        result = AIResult(
            model=self.deps.llm.model,
            prompt_version=PROMPT_VERSION,
            pr_intent_summary=raw.pr_intent_summary,
            intent_alignment=raw.intent_alignment,
            insights=insights,
            recommended_actions=raw.recommended_actions,
            uncertainty_notes=raw.uncertainty_notes,
            rejected_claims=rejected,
            escalated_to=assessment.ai_adjusted_verdict,
            escalation_insight_ids=[i.id for i in drivers],
            usage=state.get("ai_usage") or TokenUsage(),
            context_truncated=ctx.truncated,
        )
        summary = build_summary(assessment, state.get("findings", []), state.get("diff"))
        summary = summary.model_copy(update={"ai": raw.pr_intent_summary})
        validated = len(insights) - rejected
        return NodeResult(
            update={
                "assessment": assessment,
                "summary": summary,
                "ai_result": result,
                "ai_status": AIStatus.SUCCEEDED,
            },
            message=f"{validated} insight(s) validated, {rejected} rejected"
            + (f"; escalated to {result.escalated_to}" if result.escalated_to else ""),
        )

    # --- Report ----------------------------------------------------------------------------
    async def generate_report(self, state: AnalysisState) -> NodeResult:
        await save_results(self.deps.db, state)
        return NodeResult(message="Report saved")
