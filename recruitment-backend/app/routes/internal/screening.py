"""Routes for other services, not for people: /internal/v1/...

- Reached only over the Docker network: the gateway routes /api/recruitment/ and nothing else.
- Need a service token (app/core/service_tokens.py); each route also names which service may
  call it, so trusting a second service later doesn't open every internal route to it.
"""

from typing import Annotated

from fastapi import Depends, Path
from sqlalchemy.orm import Session

from app.core.context import get_current_employee_id
from app.core.database import get_db
from app.core.exceptions import ForbiddenException
from app.core.router import StandardAPIRouter
from app.core.service_tokens import SERVICE_ACTOR_PREFIX
from app.schemas.internal.screening import ScreeningInput
from app.services.application.application_service import ApplicationService

INTERNAL_PREFIX = "/internal/v1"


def require_service(name: str):
    def check() -> None:
        if get_current_employee_id() != SERVICE_ACTOR_PREFIX + name:
            raise ForbiddenException(f"Only the {name} service may call this")
    return check


router = StandardAPIRouter(prefix=INTERNAL_PREFIX, tags=["Internal (service to service)"])


@router.get(
    "/applications/{application_id}/screening-input",
    response_model=ScreeningInput,
    message="Screening input fetched",
    dependencies=[Depends(require_service("screening"))],
)
def screening_input(application_id: Annotated[int, Path(gt=0)], db: Session = Depends(get_db)):
    """The application's job, its resume criteria with the expected answers and pass mark, the
    candidate's name and contacts (to redact from the CV), and where the CV is stored."""
    return ScreeningInput.build(ApplicationService(db).get(application_id))
