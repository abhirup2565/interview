from fastapi import APIRouter

from app.routes import candidate, health

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(candidate.router)
