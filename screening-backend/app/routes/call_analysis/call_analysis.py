"""Screening calls' analyses, for HR. The same access as CV screenings (SCREENING READ to see,
UPDATE to re-run). The transcript itself is in comms_and_voice's API (COMMS READ)."""

from typing import Annotated

from fastapi import Depends, Path, Query
from sqlalchemy.orm import Session

from app.call_analysis.service import CallAnalysisService
from app.core.database import get_db
from app.core.response import APIResult
from app.core.router import StandardAPIRouter
from app.models.call_analysis import CallAnalysisStatus
from app.routes.dependencies import require_permission
from app.schemas.call_analysis import CallAnalysisDetailOut, CallAnalysisOut

IdPath = Annotated[int, Path(gt=0)]

router = StandardAPIRouter(prefix="/call-analyses", tags=["Call analyses"],
                           dependencies=[require_permission("SCREENING", "READ")])


def get_service(db: Session = Depends(get_db)) -> CallAnalysisService:
    return CallAnalysisService(db)


@router.get("", response_model=list[CallAnalysisOut], message="Call analyses fetched successfully")
def list_call_analyses(
    application_id: int | None = Query(None, gt=0),
    status: CallAnalysisStatus | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    service: CallAnalysisService = Depends(get_service),
):
    rows, total = service.list(application_id, status, skip, limit)
    return APIResult(data=rows, total_records=total)


@router.get("/{analysis_id}", response_model=CallAnalysisDetailOut, message="Call analysis fetched successfully")
def get_call_analysis(analysis_id: IdPath, service: CallAnalysisService = Depends(get_service)):
    return service.get(analysis_id)


@router.post("/{analysis_id}/rerun", response_model=CallAnalysisDetailOut, message="Call analysis queued again",
             dependencies=[require_permission("SCREENING", "UPDATE")])
def rerun_call_analysis(analysis_id: IdPath, service: CallAnalysisService = Depends(get_service)):
    return service.rerun(analysis_id)
