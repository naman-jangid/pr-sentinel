from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.db import get_session
from app.schemas.api import CreateReviewRequest, CreateReviewResponse
from app.services import reviews as service

router = APIRouter(tags=["reviews"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.post(
    "/analyses/{analysis_id}/reviews", status_code=201, response_model=CreateReviewResponse
)
async def create_review(
    analysis_id: uuid.UUID,
    body: CreateReviewRequest,
    session: SessionDep,
    x_review_token: Annotated[str | None, Header(max_length=200)] = None,
) -> CreateReviewResponse:
    """Record a human decision and re-score. Requires the analysis's `X-Review-Token`."""
    return await service.submit_review(session, analysis_id, body, x_review_token)
