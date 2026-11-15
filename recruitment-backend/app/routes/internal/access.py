"""Who may call an internal route.

Every /internal route needs a service token (the middleware checks it and records the caller
as "service:<name>"). On top of that, each route names the services it's for, so trusting a new
service doesn't open every internal route to it.
"""

from app.core.context import get_current_employee_id
from app.core.exceptions import ForbiddenException
from app.core.service_tokens import SERVICE_ACTOR_PREFIX

INTERNAL_PREFIX = "/internal/v1"


def require_service(*names: str):
    allowed = {SERVICE_ACTOR_PREFIX + name for name in names}

    def check() -> None:
        if get_current_employee_id() not in allowed:
            raise ForbiddenException(f"Only the {' or '.join(names)} service may call this")
    return check
