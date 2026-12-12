import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.main import create_app
from app.persistence.db import alembic_head
from tests.conftest import make_settings

pytestmark = pytest.mark.db


def test_readiness_ok_with_migrated_database(
    migrated_database_url: str, fake_scanners: None
) -> None:
    with TestClient(create_app(make_settings(database_url=migrated_database_url))) as client:
        body = client.get("/api/v1/health/ready").json()
    assert body["checks"]["database"]["status"] == "ok"
    assert body["checks"]["migrations"] == {
        "status": "ok",
        "current": alembic_head(),
        "head": alembic_head(),
    }
    assert body["status"] == "ok"


async def test_check_constraints_reject_invalid_values(migrated_database_url: str) -> None:
    engine = create_async_engine(migrated_database_url)
    try:
        async with engine.begin() as conn:
            analysis_id = uuid.uuid4()
            await conn.execute(
                text(
                    "INSERT INTO analyses (id, source_type, status, engine_version, ai_mode, ai_status) "
                    "VALUES (:id, 'fixture', 'queued', '0.1.0', 'auto', 'not_requested')"
                ),
                {"id": analysis_id},
            )
            await conn.execute(text("DELETE FROM analyses WHERE id = :id"), {"id": analysis_id})
        with pytest.raises(IntegrityError):
            async with engine.begin() as conn:
                await conn.execute(
                    text(
                        "INSERT INTO analyses (id, source_type, status, engine_version, ai_mode, ai_status) "
                        "VALUES (:id, 'fixture', 'bogus', '0.1.0', 'auto', 'not_requested')"
                    ),
                    {"id": uuid.uuid4()},
                )
        with pytest.raises(IntegrityError):
            async with engine.begin() as conn:
                analysis_id = uuid.uuid4()
                await conn.execute(
                    text(
                        "INSERT INTO analyses (id, source_type, status, engine_version, ai_mode, ai_status) "
                        "VALUES (:id, 'fixture', 'completed', '0.1.0', 'auto', 'not_requested')"
                    ),
                    {"id": analysis_id},
                )
                await conn.execute(
                    text(
                        "INSERT INTO review_decisions (id, analysis_id, decision, reason, "
                        "original_classification, updated_classification) "
                        "VALUES (:id, :aid, 'confirm', '   ', 'unreviewed', 'confirmed')"
                    ),
                    {"id": uuid.uuid4(), "aid": analysis_id},
                )
    finally:
        await engine.dispose()
