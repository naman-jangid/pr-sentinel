from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ProblemError
from app.core.logging import get_logger
from app.core.pr_url import InvalidPRURLError, parse_pr_url
from app.ingestion.errors import IngestionError
from app.ingestion.fixture import list_scenarios, load_scenario
from app.persistence.db import get_session
from app.risk_engine.policy import Policy
from app.schemas.api import (
    AnalysisLinks,
    AnalysisListItem,
    AnalysisView,
    CreateAnalysisRequest,
    CreateAnalysisResponse,
    CreateDemoAnalysisRequest,
    DemoScenarioView,
    ReportView,
)
from app.schemas.enums import AIMode, SourceType
from app.schemas.pr import PRRef
from app.services import analyses as service
from app.services.analysis_runner import AnalysisRunner

router = APIRouter(tags=["analyses"])
log = get_logger(__name__)
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


async def _submit(
    request: Request,
    session: AsyncSession,
    *,
    source_type: SourceType,
    ai_mode: AIMode,
    pr_ref: PRRef | None = None,
    scenario_key: str | None = None,
) -> JSONResponse:
    settings: Settings = request.app.state.settings
    runner: AnalysisRunner = request.app.state.runner
    policy: Policy = request.app.state.policy
    if runner.pending() >= settings.max_concurrent_analyses + settings.max_queued_analyses:
        raise ProblemError(
            503,
            "queue_full",
            "Analysis queue is full",
            "Please retry in a few minutes.",
            headers={"Retry-After": "120"},
        )
    ip_hash = service.hash_ip(_client_ip(request), settings.ip_hash_salt.get_secret_value())
    await service.enforce_quota(session, ip_hash, settings.rate_limit_per_hour)
    analysis, token = await service.create_analysis(
        session,
        source_type=source_type,
        ai_mode=ai_mode,
        ip_hash=ip_hash,
        policy=policy,
        pr_ref=pr_ref,
        scenario_key=scenario_key,
    )
    runner.submit(analysis.id)
    log.info(
        "audit",
        action="analysis.created",
        analysis_id=str(analysis.id),
        source_type=source_type.value,
        target=pr_ref.full_name if pr_ref else scenario_key,
        actor_ip_hash=ip_hash[:16],
    )
    body = CreateAnalysisResponse(
        analysis_id=analysis.id,
        status=analysis.status,
        review_token=token,
        links=AnalysisLinks(
            self=f"/api/v1/analyses/{analysis.id}", report=f"/api/v1/analyses/{analysis.id}/report"
        ),
    )
    return JSONResponse(body.model_dump(mode="json"), status_code=202)


@router.post("/analyses", status_code=202, response_model=CreateAnalysisResponse)
async def create_analysis(
    body: CreateAnalysisRequest, request: Request, session: SessionDep
) -> JSONResponse:
    try:
        ref = parse_pr_url(body.pr_url)
    except InvalidPRURLError as exc:
        raise ProblemError(400, "invalid_pr_url", "Invalid pull request URL", str(exc)) from exc
    return await _submit(
        request, session, source_type=SourceType.GITHUB, ai_mode=body.options.ai_mode, pr_ref=ref
    )


@router.get("/analyses", response_model=list[AnalysisListItem])
async def list_analyses(
    request: Request, session: SessionDep, limit: Annotated[int, Query(ge=1, le=50)] = 10
) -> list[AnalysisListItem]:
    if not request.app.state.settings.analysis_listing_enabled:
        raise ProblemError(404, "not_found", "Not found")
    return await service.list_recent(session, limit)


@router.get("/analyses/{analysis_id}", response_model=AnalysisView)
async def get_analysis(analysis_id: uuid.UUID, session: SessionDep) -> AnalysisView:
    return service.to_view(await service.load_analysis(session, analysis_id))


@router.get("/analyses/{analysis_id}/report", response_model=ReportView)
async def get_report(analysis_id: uuid.UUID, session: SessionDep) -> ReportView:
    analysis = await service.load_analysis(session, analysis_id)
    return await service.build_report(session, analysis)


@router.get("/demo/scenarios", response_model=list[DemoScenarioView])
async def demo_scenarios(request: Request) -> list[DemoScenarioView]:
    root = request.app.state.settings.fixtures_root
    return [
        DemoScenarioView(key=s.key, title=s.title, description=s.description, simulated=s.simulated)
        for s in list_scenarios(root)
        if s.demo
    ]


@router.post(
    "/demo/scenarios/{key}/analyses", status_code=202, response_model=CreateAnalysisResponse
)
async def run_demo(
    key: str, request: Request, session: SessionDep, body: CreateDemoAnalysisRequest | None = None
) -> JSONResponse:
    try:
        scenario = load_scenario(request.app.state.settings.fixtures_root, key)
    except IngestionError as exc:
        raise ProblemError(404, "scenario_not_found", "Unknown demo scenario") from exc
    options = body.options if body else CreateDemoAnalysisRequest().options
    return await _submit(
        request,
        session,
        source_type=SourceType.FIXTURE,
        ai_mode=options.ai_mode,
        scenario_key=scenario.key,
    )


@router.get("/policies/active", tags=["policies"])
async def active_policy(request: Request) -> dict[str, object]:
    policy: Policy = request.app.state.policy
    return {"hash": policy.content_hash(), "policy": policy.model_dump(mode="json")}
