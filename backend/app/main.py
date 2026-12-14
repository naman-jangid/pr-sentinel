"""FastAPI application factory."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response

from app import __version__
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import install_error_handlers
from app.core.http import SafeHttpClient
from app.core.logging import configure_logging, get_logger
from app.ingestion.github import GitHubClient
from app.llm.gemini import GeminiProvider
from app.persistence.db import Database
from app.risk_engine.policy import get_active_policy
from app.scanners.registry import REGISTRY_MAX_BYTES
from app.services.analysis_runner import AnalysisRunner

log = get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.db = Database(settings.database_url)
        app.state.policy = get_active_policy()
        app.state.http = SafeHttpClient()
        token = settings.github_token.get_secret_value() if settings.github_token else None
        app.state.registry_http = SafeHttpClient(timeout_s=20.0, max_bytes=REGISTRY_MAX_BYTES)
        app.state.llm_http = SafeHttpClient(
            timeout_s=settings.llm_timeout_s,
            connect_timeout_s=20.0,
            max_bytes=2 * 1024 * 1024,
        )
        llm = None
        if settings.gemini_api_key is not None and settings.gemini_model is not None:
            llm = GeminiProvider(
                app.state.llm_http,
                settings.gemini_api_key,
                settings.gemini_model,
                settings.llm_max_output_tokens,
            )
        app.state.runner = AnalysisRunner(
            settings,
            app.state.db,
            GitHubClient(app.state.http, token),
            app.state.policy,
            app.state.registry_http,
            llm,
        )
        try:
            await app.state.runner.recover_interrupted()
        except Exception:
            log.exception("startup_recovery_failed")
        log.info(
            "startup",
            version=__version__,
            app_env=settings.app_env,
            integrations=settings.integrations_summary(),
        )
        try:
            yield
        finally:
            await app.state.runner.shutdown()
            await app.state.http.aclose()
            await app.state.registry_http.aclose()
            await app.state.llm_http.aclose()
            await app.state.db.dispose()
            log.info("shutdown")

    app = FastAPI(
        title="PR Sentinel API",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    install_error_handlers(app)

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid.uuid4().hex[:16]
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.monotonic()
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.unbind_contextvars("request_id")
        response.headers["X-Request-ID"] = request_id
        if not request.url.path.startswith("/api/v1/health"):
            log.info(
                "request",
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                duration_ms=int((time.monotonic() - started) * 1000),
                request_id=request_id,
            )
        return response

    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
