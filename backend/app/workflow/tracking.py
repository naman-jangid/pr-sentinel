"""Step recording: every node's start/finish is written to `analysis_steps`."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import update

from app.core.logging import get_logger
from app.ingestion.errors import IngestionError
from app.models import AnalysisStep
from app.persistence.db import Database
from app.schemas.enums import StepStatus
from app.schemas.findings import NodeError
from app.workflow.state import AnalysisState

log = get_logger(__name__)


@dataclass
class NodeResult:
    update: dict[str, Any] = field(default_factory=dict)
    status: StepStatus = StepStatus.SUCCEEDED
    message: str | None = None


NodeFn = Callable[[AnalysisState], Awaitable[NodeResult]]


class StepRecorder:
    def __init__(self, db: Database, analysis_id: uuid.UUID) -> None:
        self._db = db
        self._analysis_id = analysis_id

    async def record(self, node: str, **values: Any) -> None:
        async with self._db.sessionmaker() as session:
            await session.execute(
                update(AnalysisStep)
                .where(AnalysisStep.analysis_id == self._analysis_id, AnalysisStep.node == node)
                .values(**values)
            )
            await session.commit()

    async def skip(self, node: str, message: str) -> None:
        now = datetime.now(UTC)
        await self.record(
            node,
            status=StepStatus.SKIPPED.value,
            started_at=now,
            finished_at=now,
            duration_ms=0,
            message=message,
        )


def tracked(
    name: str, fn: NodeFn, recorder: StepRecorder, *, fatal: bool
) -> Callable[[AnalysisState], Awaitable[dict[str, Any]]]:
    """Wrap a node: record start/finish; non-fatal failures degrade instead of aborting."""

    async def wrapper(state: AnalysisState) -> dict[str, Any]:
        started = datetime.now(UTC)
        t0 = time.monotonic()
        await recorder.record(name, status=StepStatus.RUNNING.value, started_at=started)
        try:
            result = await fn(state)
        except Exception as exc:
            duration = int((time.monotonic() - t0) * 1000)
            code = exc.code if isinstance(exc, IngestionError) else "node_failed"
            message = exc.message if isinstance(exc, IngestionError) else type(exc).__name__
            await recorder.record(
                name,
                status=StepStatus.FAILED.value,
                finished_at=datetime.now(UTC),
                duration_ms=duration,
                message=message[:500],
            )
            if fatal:
                raise
            log.exception("node_failed", node=name)
            return {"node_errors": [NodeError(node=name, code=code, message=message[:500])]}
        await recorder.record(
            name,
            status=result.status.value,
            finished_at=datetime.now(UTC),
            duration_ms=int((time.monotonic() - t0) * 1000),
            message=result.message,
        )
        return result.update

    return wrapper
