from fastapi import APIRouter

from app.routes.call_analysis import call_analysis
from app.routes.health import health
from app.routes.screening import screening

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(screening.router)
api_router.include_router(call_analysis.router)
