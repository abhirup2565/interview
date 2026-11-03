from fastapi import Depends, Query, status
from sqlalchemy.orm import Session

from app.schemas.candidate.candidate import CandidateCreate, CandidateOut, CandidateUpdate
from app.services.candidate.candidate_service import CandidateService
from app.core.database import get_db
from app.core.response import APIResult
from app.core.router import StandardAPIRouter
from app.routes.dependencies import get_current_user

# Any signed-in user; the token is enforced by AuthMiddleware.
router = StandardAPIRouter(
    prefix="/candidates", tags=["Candidates"], dependencies=[Depends(get_current_user)]
)


def get_service(db: Session = Depends(get_db)) -> CandidateService:
    return CandidateService(db)


@router.get("", response_model=list[CandidateOut], message="Candidates fetched successfully")
def list_candidates(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    service: CandidateService = Depends(get_service),
):
    items, total = service.list(skip, limit)
    return APIResult(data=items, total_records=total)


@router.get("/{candidate_id}", response_model=CandidateOut, message="Candidate fetched successfully")
def get_candidate(candidate_id: int, service: CandidateService = Depends(get_service)):
    return service.get(candidate_id)


@router.post(
    "",
    response_model=CandidateOut,
    status_code=status.HTTP_201_CREATED,
    message="Candidate created successfully",
)
def create_candidate(payload: CandidateCreate, service: CandidateService = Depends(get_service)):
    return service.create(payload)


@router.patch("/{candidate_id}", response_model=CandidateOut, message="Candidate updated successfully")
def update_candidate(
    candidate_id: int,
    payload: CandidateUpdate,
    service: CandidateService = Depends(get_service),
):
    return service.update(candidate_id, payload)


@router.delete("/{candidate_id}", message="Candidate deleted successfully")
def delete_candidate(candidate_id: int, service: CandidateService = Depends(get_service)):
    service.delete(candidate_id)
