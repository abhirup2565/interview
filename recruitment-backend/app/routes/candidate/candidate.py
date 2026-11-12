"""Candidates and applications (read-only). Both are created only from application mails:
Notification reads the mail, the worker here creates them (app/services/application/intake.py).

Access: READ on CANDIDATE (candidates) and on APPLICATION (applications and their resumes).
"""

from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import Depends, Path, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import ActionCode, ResourceCode
from app.core.response import APIResult
from app.core.router import StandardAPIRouter
from app.models.application import ApplicationStatusCode
from app.routes.dependencies import require_permission
from app.schemas.candidate.candidate import ApplicationOut, CandidateOut
from app.services.application.application_service import ApplicationService
from app.services.candidate.candidate_service import CandidateService

IdPath = Annotated[int, Path(gt=0)]


def get_application_service(db: Session = Depends(get_db)) -> ApplicationService:
    return ApplicationService(db)

router = StandardAPIRouter(prefix="/candidates", tags=["Candidates"],
                           dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.CANDIDATE))])
applications_router = StandardAPIRouter(prefix="/applications", tags=["Applications"],
                                        dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.APPLICATION))])


@router.get("", response_model=list[CandidateOut], message="Candidates fetched successfully")
def list_candidates(
    search: str | None = Query(None, max_length=100, description="Name, email or phone contains"),
    skip: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    items, total = CandidateService(db).list(skip, limit, search)
    return APIResult(data=[CandidateOut.build(c) for c in items], total_records=total)


@router.get("/{candidate_id}", response_model=CandidateOut, message="Candidate fetched successfully")
def get_candidate(candidate_id: IdPath, db: Session = Depends(get_db)):
    return CandidateOut.build(CandidateService(db).get(candidate_id))


@applications_router.get("", response_model=list[ApplicationOut], message="Applications fetched successfully")
def list_applications(
    job_code: str | None = Query(None, max_length=20),
    status: ApplicationStatusCode | None = Query(None),
    search: str | None = Query(None, max_length=100, description="Candidate name or email contains"),
    suggestion: Literal["PASS", "BELOW"] | None = Query(None, description="The CV screening's suggestion"),
    order: Literal["newest", "score"] = Query("newest", description="newest first, or highest screening score first"),
    skip: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    service: ApplicationService = Depends(get_application_service),
):
    items, total = service.list(job_code, status, search, skip, limit, suggestion=suggestion, order=order)
    return APIResult(data=[ApplicationOut.build(a) for a in items], total_records=total)


@applications_router.get("/{application_id}", response_model=ApplicationOut, message="Application fetched successfully")
def get_application(application_id: IdPath, service: ApplicationService = Depends(get_application_service)):
    return ApplicationOut.build(service.get(application_id))


@applications_router.get("/{application_id}/cv", response_class=StreamingResponse)
def download_cv(application_id: IdPath, service: ApplicationService = Depends(get_application_service)) -> StreamingResponse:
    document = service.download_cv(application_id)

    def chunks():
        with document.stream as stream:
            while chunk := stream.read(64 * 1024):
                yield chunk

    return StreamingResponse(
        chunks(),
        media_type=document.content_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(document.filename)}"},
    )
