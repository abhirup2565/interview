from fastapi import APIRouter

from app.routes.health import health
from app.routes.screening import screening

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(screening.router)
