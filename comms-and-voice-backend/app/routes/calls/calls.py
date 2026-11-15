"""Screening-call invitations and transcripts, for HR; and the public view of a link, for candidates.

Access (granted on Recruitment's role screens, carried in the token): COMMS CREATE to invite,
COMMS READ to see invitations and transcripts, COMMS UPDATE to cancel.
"""

from typing import Annotated

from fastapi import Depends, Path, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.exceptions import NotFoundException
from app.core.response import APIResult
from app.core.router import StandardAPIRouter
from app.calls.invitations import InvitationService
from app.models.calls import Call, InvitationStatus
from app.routes.dependencies import require_permission
from app.schemas.calls import CallDetailOut, InvitationCreate, InvitationOut, PublicCallView

IdPath = Annotated[int, Path(gt=0)]


def get_service(db: Session = Depends(get_db)) -> InvitationService:
    return InvitationService(db)


invitations_router = StandardAPIRouter(prefix="/invitations", tags=["Invitations"])


@invitations_router.post("", response_model=InvitationOut, status_code=201, message="Invitation sent",
                         dependencies=[require_permission("COMMS", "CREATE")])
def invite(payload: InvitationCreate, service: InvitationService = Depends(get_service)):
    """Invite an application's candidate to a screening call. Notification emails them the link."""
    return service.invite(payload.application_id)


@invitations_router.get("", response_model=list[InvitationOut], message="Invitations fetched successfully",
                        dependencies=[require_permission("COMMS", "READ")])
def list_invitations(
    application_id: int | None = Query(None, gt=0),
    status: InvitationStatus | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    service: InvitationService = Depends(get_service),
):
    rows, total = service.list(application_id, status, skip, limit)
    return APIResult(data=rows, total_records=total)


@invitations_router.post("/{invitation_id}/cancel", response_model=InvitationOut, message="Invitation cancelled",
                         dependencies=[require_permission("COMMS", "UPDATE")])
def cancel_invitation(invitation_id: IdPath, service: InvitationService = Depends(get_service)):
    return service.cancel(invitation_id)


calls_router = StandardAPIRouter(prefix="/calls", tags=["Calls"], dependencies=[require_permission("COMMS", "READ")])


@calls_router.get("/{call_id}", response_model=CallDetailOut, message="Call fetched successfully")
def get_call(call_id: IdPath, db: Session = Depends(get_db)):
    """A call with its transcript."""
    return load_call(db, call_id)


def load_call(db: Session, call_id: int) -> Call:
    call = db.scalar(select(Call).where(Call.id == call_id).options(selectinload(Call.turns)))
    if call is None:
        raise NotFoundException(f"Call {call_id} not found")
    return call


# Public: the candidate's page, before the call. The token in the path is the only key.
public_router = StandardAPIRouter(prefix="/call", tags=["Candidate call (public)"])


@public_router.get("/{token}", response_model=PublicCallView, message="Call link checked")
def call_link(token: Annotated[str, Path(min_length=10, max_length=200)], service: InvitationService = Depends(get_service)):
    return service.public_view(token)


__all__ = ["calls_router", "invitations_router", "load_call", "public_router"]
