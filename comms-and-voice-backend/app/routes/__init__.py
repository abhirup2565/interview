from fastapi import APIRouter

from app.routes.calls import calls
from app.routes.health import health

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(calls.invitations_router)
api_router.include_router(calls.calls_router)
api_router.include_router(calls.public_router)
