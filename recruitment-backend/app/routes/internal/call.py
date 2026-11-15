"""The screening call's input, for the services that run and analyse the call.

    comms_and_voice  briefs the AI interviewer (every question and selection criterion, the job's
                     answers for the candidate's questions) and addresses the invitation
    screening        analyses the call's transcript against the same selection criteria
"""

from typing import Annotated

from fastapi import Depends, Path
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.router import StandardAPIRouter
from app.routes.internal.access import INTERNAL_PREFIX, require_service
from app.schemas.internal.call import CallInput
from app.services.application.application_service import ApplicationService

router = StandardAPIRouter(prefix=INTERNAL_PREFIX, tags=["Internal (service to service)"])


@router.get(
    "/applications/{application_id}/call-input",
    response_model=CallInput,
    message="Call input fetched",
    dependencies=[Depends(require_service("comms_and_voice", "screening"))],
)
def call_input(application_id: Annotated[int, Path(gt=0)], db: Session = Depends(get_db)):
    """The job, all its selection criteria and questions (with the job's own answers), and the
    candidate's name and contacts."""
    return CallInput.build(ApplicationService(db).get(application_id))
