"""Runs analyses as bounded in-process asyncio tasks (decision D2)."""

from __future__ import annotations

import asyncio
import shutil
import uuid
from datetime import UTC, datetime

from sqlalchemy import update

from app.core.config import Settings
from app.core.http import SafeHttpClient
from app.core.logging import get_logger
from app.ingestion.errors import IngestionError
from app.ingestion.github import GitHubClient
from app.ingestion.workspace import remove_workspace
from app.llm.provider import LLMProvider
from app.models import Analysis, AnalysisStep
from app.persistence.db import Database
from app.risk_engine.policy import Policy
from app.schemas.enums import AIMode, AnalysisStatus, SourceType, StepStatus
from app.schemas.pr import PRRef
from app.workflow.graph import build_graph
from app.workflow.nodes import WorkflowDeps
from app.workflow.state import AnalysisRequest
from app.workflow.tracking import StepRecorder

log = get_logger(__name__)

ANALYSIS_TIMEOUT_S = 600.0


class AnalysisRunner:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        github: GitHubClient,
        policy: Policy,
        registry_http: SafeHttpClient,
        llm: LLMProvider | None = None,
    ) -> None:
        self._settings = settings
        self._db = db
        self._deps = WorkflowDeps(
            settings=settings,
            db=db,
            github=github,
            policy=policy,
            registry_http=registry_http,
            llm=llm,
        )
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_analyses)
        self._tasks: set[asyncio.Task[None]] = set()

    def pending(self) -> int:
        return len(self._tasks)

    def submit(self, analysis_id: uuid.UUID) -> None:
        task = asyncio.create_task(self._run(analysis_id), name=f"analysis-{analysis_id}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def wait_idle(self) -> None:
        """Test helper: wait for all submitted analyses to finish."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    async def _run(self, analysis_id: uuid.UUID) -> None:
        async with self._semaphore:
            await self._execute(analysis_id)

    async def _load_request(self, analysis_id: uuid.UUID) -> AnalysisRequest:
        async with self._db.sessionmaker() as session:
            analysis = await session.get(Analysis, analysis_id)
            if analysis is None:
                raise LookupError(f"analysis {analysis_id} not found")
            analysis.status = AnalysisStatus.RUNNING.value
            analysis.started_at = datetime.now(UTC)
            await session.commit()
            pr_ref = None
            if analysis.source_type == SourceType.GITHUB and analysis.owner and analysis.repo:
                pr_ref = PRRef(
                    owner=analysis.owner, repo=analysis.repo, number=analysis.pr_number or 0
                )
            return AnalysisRequest(
                analysis_id=analysis.id,
                source_type=SourceType(analysis.source_type),
                pr_ref=pr_ref,
                scenario_key=analysis.scenario_key,
                ai_mode=AIMode(analysis.ai_mode),
            )

    async def _execute(self, analysis_id: uuid.UUID) -> None:
        log.info("analysis_started", analysis_id=str(analysis_id))
        try:
            request = await self._load_request(analysis_id)
            graph = build_graph(self._deps, StepRecorder(self._db, analysis_id))
            await asyncio.wait_for(graph.ainvoke({"request": request}), timeout=ANALYSIS_TIMEOUT_S)
            log.info("analysis_completed", analysis_id=str(analysis_id))
        except IngestionError as exc:
            log.info("analysis_failed", analysis_id=str(analysis_id), code=exc.code)
            await self._fail(analysis_id, exc.code, exc.message)
        except TimeoutError:
            await self._fail(
                analysis_id, "analysis_timeout", "The analysis exceeded its time limit."
            )
        except asyncio.CancelledError:
            await asyncio.shield(
                self._fail(analysis_id, "interrupted", "The server stopped during the analysis.")
            )
            raise
        except Exception:
            log.exception("analysis_crashed", analysis_id=str(analysis_id))
            await self._fail(analysis_id, "internal_error", "Unexpected error during the analysis.")
        finally:
            remove_workspace(self._settings.workspace_root / str(analysis_id))

    async def _fail(self, analysis_id: uuid.UUID, code: str, message: str) -> None:
        now = datetime.now(UTC)
        try:
            async with self._db.sessionmaker() as session, session.begin():
                await session.execute(
                    update(Analysis)
                    .where(Analysis.id == analysis_id)
                    .values(
                        status=AnalysisStatus.FAILED.value,
                        error_code=code,
                        error_message=message[:1000],
                        completed_at=now,
                    )
                )
                await session.execute(
                    update(AnalysisStep)
                    .where(
                        AnalysisStep.analysis_id == analysis_id,
                        AnalysisStep.status == StepStatus.PENDING.value,
                    )
                    .values(
                        status=StepStatus.SKIPPED.value,
                        message="Not run: the analysis stopped earlier",
                    )
                )
                await session.execute(
                    update(AnalysisStep)
                    .where(
                        AnalysisStep.analysis_id == analysis_id,
                        AnalysisStep.status == StepStatus.RUNNING.value,
                    )
                    .values(status=StepStatus.FAILED.value, finished_at=now)
                )
        except Exception:
            log.exception("analysis_fail_record_error", analysis_id=str(analysis_id))

    async def recover_interrupted(self) -> None:
        """On startup: analyses left queued/running by a previous process cannot resume."""
        async with self._db.sessionmaker() as session, session.begin():
            result = await session.execute(
                update(Analysis)
                .where(
                    Analysis.status.in_([AnalysisStatus.QUEUED.value, AnalysisStatus.RUNNING.value])
                )
                .values(
                    status=AnalysisStatus.FAILED.value,
                    error_code="interrupted",
                    error_message=(
                        "The server restarted before this analysis finished. Please run it again."
                    ),
                    completed_at=datetime.now(UTC),
                )
            )
        if result.rowcount:  # type: ignore[attr-defined]
            log.warning("recovered_interrupted_analyses", count=result.rowcount)  # type: ignore[attr-defined]
        root = self._settings.workspace_root
        if root.is_dir():
            for child in root.iterdir():
                shutil.rmtree(child, ignore_errors=True)

    async def shutdown(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*list(self._tasks), return_exceptions=True)
