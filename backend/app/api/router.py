from fastapi import APIRouter

from app.api import analyses, health

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(analyses.router)
