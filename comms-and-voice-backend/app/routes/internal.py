"""Routes for other services, not for people: /internal/v1/... (service tokens only; never routed by
the gateway). Each route names the services that may call it."""

from typing import Annotated

from fastapi import Depends, Path
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.context import get_current_employee_id
from app.core.database import get_db
from app.core.exceptions import ForbiddenException, NotFoundException
from app.models.calls import Call, CallInvitation
from app.core.router import StandardAPIRouter
from app.core.service_tokens import SERVICE_ACTOR_PREFIX
from app.routes.calls.calls import load_call
from app.schemas.calls import CallDetailOut, InvitationTranscriptOut

INTERNAL_PREFIX = "/internal/v1"


def require_service(*names: str):
    allowed = {SERVICE_ACTOR_PREFIX + name for name in names}

    def check() -> None:
        if get_current_employee_id() not in allowed:
            raise ForbiddenException(f"Only the {' or '.join(names)} service may call this")
    return check


router = StandardAPIRouter(prefix=INTERNAL_PREFIX, tags=["Internal (service to service)"])


@router.get("/calls/{call_id}/transcript", response_model=CallDetailOut, message="Transcript fetched",
            dependencies=[Depends(require_service("screening"))])
def transcript(call_id: Annotated[int, Path(gt=0)], db: Session = Depends(get_db)):
    """A call and its turns, for Screening to analyse."""
    return load_call(db, call_id)


@router.get("/invitations/{invitation_id}/transcript", response_model=InvitationTranscriptOut,
            message="Transcript fetched", dependencies=[Depends(require_service("screening"))])
def invitation_transcript(invitation_id: Annotated[int, Path(gt=0)], db: Session = Depends(get_db)):
    """Every call of an invitation with its turns: what call.completed points Screening to."""
    invitation = db.scalar(
        select(CallInvitation).where(CallInvitation.id == invitation_id)
        .options(selectinload(CallInvitation.calls).selectinload(Call.turns), selectinload(CallInvitation.checklist))
    )
    if invitation is None:
        raise NotFoundException(f"Invitation {invitation_id} not found")
    return invitation
