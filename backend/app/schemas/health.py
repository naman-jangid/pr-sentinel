"""Health/readiness response models (consumed by frontend/types/api.ts)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

ScannerKey = Literal["semgrep", "gitleaks", "osv_scanner", "guarddog"]


class DatabaseCheck(BaseModel):
    status: Literal["ok", "error"]
    detail: str | None = None


class MigrationsCheck(BaseModel):
    status: Literal["ok", "pending", "error"]
    current: str | None = None
    head: str | None = None


class ScannerCheck(BaseModel):
    status: Literal["ok", "missing", "error"]
    version: str | None = None


class ReadinessChecks(BaseModel):
    database: DatabaseCheck
    migrations: MigrationsCheck
    scanners: dict[ScannerKey, ScannerCheck]


class ReadinessResponse(BaseModel):
    status: Literal["ok", "degraded", "unavailable"]
    version: str
    checks: ReadinessChecks


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"
