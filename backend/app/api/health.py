from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app import __version__
from app.core.logging import get_logger
from app.persistence.db import Database, alembic_head
from app.scanners.versions import get_scanner_versions
from app.schemas.health import (
    DatabaseCheck,
    LivenessResponse,
    MigrationsCheck,
    ReadinessChecks,
    ReadinessResponse,
)

router = APIRouter(prefix="/health", tags=["health"])
log = get_logger(__name__)

_DB_TIMEOUT_S = 3.0


@router.get("/live", response_model=LivenessResponse)
async def live() -> LivenessResponse:
    return LivenessResponse()


async def _check_database(db: Database) -> tuple[DatabaseCheck, MigrationsCheck]:
    head = alembic_head()
    try:
        await asyncio.wait_for(db.ping(), timeout=_DB_TIMEOUT_S)
        current = await asyncio.wait_for(db.current_revision(), timeout=_DB_TIMEOUT_S)
    except Exception as exc:  # report, don't crash: readiness must always answer
        log.warning("readiness_db_error", error_type=type(exc).__name__)
        return (
            DatabaseCheck(status="error", detail=f"database unreachable ({type(exc).__name__})"),
            MigrationsCheck(status="error", current=None, head=head),
        )
    migrations_status = "ok" if current is not None and current == head else "pending"
    return DatabaseCheck(status="ok"), MigrationsCheck(
        status=migrations_status, current=current, head=head
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse, "description": "Database unavailable"}},
)
async def ready(request: Request) -> JSONResponse:
    (database, migrations), scanners = await asyncio.gather(
        _check_database(request.app.state.db), get_scanner_versions()
    )
    if database.status != "ok":
        status = "unavailable"
    elif migrations.status != "ok" or any(s.status != "ok" for s in scanners.values()):
        status = "degraded"
    else:
        status = "ok"
    body = ReadinessResponse(
        status=status,
        version=__version__,
        checks=ReadinessChecks(database=database, migrations=migrations, scanners=scanners),
    )
    return JSONResponse(body.model_dump(), status_code=503 if status == "unavailable" else 200)
