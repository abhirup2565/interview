from fastapi import APIRouter

from app.routes.health import health
from app.routes.intake import inbound_email

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(inbound_email.router)
