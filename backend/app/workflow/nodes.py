"""Workflow node implementations. Each returns a NodeResult; tracking is applied in graph.py."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import update

from app.core.config import Settings
from app.ingestion.errors import IngestionError
from app.ingestion.fixture import load_scenario, materialize_fixture
from app.ingestion.github import GitHubClient
from app.ingestion.workspace import create_workspace, fetch_github_pr, finalize_workspace
from app.models import Analysis
from app.persistence.db import Database
from app.persistence.results import save_results
from app.risk_engine.explain import build_summary
from app.risk_engine.normalize import normalize
from app.risk_engine.policy import Policy
from app.risk_engine.score import CAP_SECRETS, ScoringInput, assess
from app.scanners import gitleaks
from app.scanners.versions import get_scanner_versions
from app.schemas.enums import AIMode, AIStatus, ScannerName, ScannerStatus, SourceType, StepStatus
from app.schemas.findings import ScannerRun
from app.schemas.pr import DiffSummary, PRMetadata
from app.workflow.state import AnalysisState
from app.workflow.tracking import NodeResult

NOT_IMPLEMENTED = "Not implemented yet"
_SEMGREP_LANGUAGES = frozenset(
    {"python", "javascript", "typescript", "go", "java", "kotlin", "ruby", "php", "yaml",
     "json", "dockerfile", "terraform", "csharp", "rust", "shell"}
)  # fmt: skip


@dataclass
class WorkflowDeps:
    settings: Settings
    db: Database
    github: GitHubClient
    policy: Policy


def _applicable(scanner: ScannerName, diff: DiffSummary | None) -> bool:
    if diff is None:
        return True
    live = [f for f in diff.files if f.status != "removed"]
    if scanner == ScannerName.SEMGREP:
        return any(f.language in _SEMGREP_LANGUAGES for f in live)
    if scanner == ScannerName.OSV_SCANNER:
        return any(f.is_lockfile for f in diff.files)
    if scanner in (ScannerName.GUARDDOG, ScannerName.REGISTRY_METADATA):
        return any(f.is_manifest or f.is_lockfile for f in diff.files)
    return True


def _not_implemented_run(scanner: ScannerName, state: AnalysisState, task: str) -> NodeResult:
    applicable = _applicable(scanner, state.get("diff"))
    reason = f"{NOT_IMPLEMENTED} (planned in {task})" if applicable else "Not applicable to this PR"
    run = ScannerRun(
        scanner=scanner, status=ScannerStatus.SKIPPED, applicable=applicable, reason=reason
    )
    return NodeResult(update={"scanner_runs": [run]}, status=StepStatus.SKIPPED, message=reason)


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
                owner="fixtures", repo=scenario.key, number=1, url=f"fixture://{scenario.key}",
                title=scenario.pr.title, body=scenario.pr.body, author=scenario.pr.author,
                state="open", base_ref=scenario.pr.base_ref, head_ref=scenario.pr.head_ref,
                base_sha="", head_sha="", labels=scenario.pr.labels, source="fixture",
            )  # fmt: skip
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
        run, findings = await gitleaks.scan(state["workspace"], versions["gitleaks"].version)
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

    async def run_semgrep(self, state: AnalysisState) -> NodeResult:
        return _not_implemented_run(ScannerName.SEMGREP, state, "T5")

    async def run_osv(self, state: AnalysisState) -> NodeResult:
        return _not_implemented_run(ScannerName.OSV_SCANNER, state, "T5")

    async def run_guarddog(self, state: AnalysisState) -> NodeResult:
        return _not_implemented_run(ScannerName.GUARDDOG, state, "T5")

    async def fetch_package_metadata(self, state: AnalysisState) -> NodeResult:
        return _not_implemented_run(ScannerName.REGISTRY_METADATA, state, "T5")

    async def analyze_dependency_changes(self, state: AnalysisState) -> NodeResult:
        diff = state.get("diff")
        changed = diff is not None and any(f.is_manifest or f.is_lockfile for f in diff.files)
        if not changed:
            return NodeResult(status=StepStatus.SKIPPED, message="No dependency manifests changed")
        return NodeResult(
            update={"not_analysed": ["Dependency change analysis: not implemented yet (T5)"]},
            status=StepStatus.SKIPPED,
            message=f"{NOT_IMPLEMENTED} (planned in T5)",
        )

    async def build_import_graph(self, state: AnalysisState) -> NodeResult:
        return NodeResult(status=StepStatus.SKIPPED, message=f"{NOT_IMPLEMENTED} (planned in T6)")

    async def calculate_blast_radius(self, state: AnalysisState) -> NodeResult:
        return NodeResult(
            update={
                "not_analysed": [
                    "Repository blast radius and test mapping: not implemented yet (T6)"
                ]
            },
            status=StepStatus.SKIPPED,
            message=f"{NOT_IMPLEMENTED} (planned in T6)",
        )

    async def correlate_findings(self, state: AnalysisState) -> NodeResult:
        findings = normalize(state.get("raw_findings", []))
        return NodeResult(
            update={"findings": findings},
            message=f"{len(findings)} finding(s) after de-duplication (correlation rules: T7)",
        )

    async def calculate_risk_score(self, state: AnalysisState) -> NodeResult:
        assessment = assess(
            ScoringInput(
                findings=state.get("findings", []),
                scanner_runs=state.get("scanner_runs", []),
                capabilities=set(state.get("capabilities", [])),
                not_analysed=state.get("not_analysed", []),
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

    # --- AI (T8) ---------------------------------------------------------------------------
    def decide_ai(self, state: AnalysisState) -> tuple[AIStatus, str | None]:
        if state["request"].ai_mode == AIMode.NEVER:
            return AIStatus.SKIPPED, "disabled_by_request"
        return AIStatus.SKIPPED, "not_implemented"

    async def contextual_llm_analysis(self, state: AnalysisState) -> NodeResult:
        return NodeResult(status=StepStatus.SKIPPED, message=f"{NOT_IMPLEMENTED} (planned in T8)")

    async def validate_evidence(self, state: AnalysisState) -> NodeResult:
        return NodeResult(status=StepStatus.SKIPPED, message=f"{NOT_IMPLEMENTED} (planned in T8)")

    # --- Report ----------------------------------------------------------------------------
    async def generate_report(self, state: AnalysisState) -> NodeResult:
        await save_results(self.deps.db, state)
        return NodeResult(message="Report saved")
