from __future__ import annotations

import asyncio
import os
from collections.abc import Iterator

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

from app.core.config import Settings
from app.persistence.db import ALEMBIC_INI, BACKEND_DIR
from app.schemas.health import ScannerCheck

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://prsentinel:prsentinel@localhost:5433/prsentinel_test",
)
UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://nobody:nothing@127.0.0.1:1/none"


@pytest.fixture(autouse=True)
def _isolated_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings in tests never read the developer's or container's environment (.env via compose)."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


def make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "app_env": "test",
        "database_url": UNREACHABLE_DATABASE_URL,
        "log_format": "console",
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[call-arg]


@pytest.fixture
def fake_scanners(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _fake(refresh: bool = False) -> dict[str, ScannerCheck]:
        return {
            name: ScannerCheck(status="ok", version="1.0.0")
            for name in ("semgrep", "gitleaks", "osv_scanner", "guarddog")
        }

    monkeypatch.setattr("app.api.health.get_scanner_versions", _fake)


async def _ensure_database(url: str) -> None:
    parsed = make_url(url)
    admin = parsed.set(drivername="postgresql", database="postgres")
    conn = await asyncpg.connect(admin.render_as_string(hide_password=False), timeout=3)
    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", parsed.database
        )
        if not exists:
            await conn.execute(f'CREATE DATABASE "{parsed.database}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def migrated_database_url() -> Iterator[str]:
    """A test database migrated to head. Skips if Postgres is not reachable (run `make db`)."""
    try:
        asyncio.run(_ensure_database(TEST_DATABASE_URL))
    except (OSError, asyncpg.PostgresError, TimeoutError) as exc:
        pytest.skip(f"test database unavailable ({type(exc).__name__}); run `make db`")
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield TEST_DATABASE_URL
