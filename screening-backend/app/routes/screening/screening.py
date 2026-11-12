"""CV screening results, for HR.

Access (granted on Recruitment's role screens, carried in the token): SCREENING READ to see
them, SCREENING UPDATE to re-run one. The scores are suggestions: a person decides.
"""

from typing import Annotated

from fastapi import Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.response import APIResult
from app.core.router import StandardAPIRouter
from app.models.screening import ScreeningStatus, Suggestion
from app.routes.dependencies import require_permission
from app.schemas.screening import ScreeningDetailOut, ScreeningOut
from app.screening.service import ScreeningService

IdPath = Annotated[int, Path(gt=0)]

router = StandardAPIRouter(prefix="/screenings", tags=["Screenings"],
                           dependencies=[require_permission("SCREENING", "READ")])


def get_service(db: Session = Depends(get_db)) -> ScreeningService:
    return ScreeningService(db)


@router.get("", response_model=list[ScreeningOut], message="Screenings fetched successfully")
def list_screenings(
    application_id: int | None = Query(None, gt=0),
    job_code: str | None = Query(None, max_length=20),
    status: ScreeningStatus | None = Query(None),
    suggestion: Suggestion | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    service: ScreeningService = Depends(get_service),
):
    rows, total = service.list(application_id, job_code, status, suggestion, skip, limit)
    return APIResult(data=rows, total_records=total)


@router.get("/{screening_id}", response_model=ScreeningDetailOut, message="Screening fetched successfully")
def get_screening(screening_id: IdPath, service: ScreeningService = Depends(get_service)):
    return service.get(screening_id)


@router.post(
    "/{screening_id}/rerun",
    response_model=ScreeningDetailOut,
    message="Screening queued again",
    dependencies=[require_permission("SCREENING", "UPDATE")],
)
def rerun_screening(screening_id: IdPath, service: ScreeningService = Depends(get_service)):
    return service.rerun(screening_id)
