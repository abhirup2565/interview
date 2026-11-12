"""Screenings as the API returns them: a summary for lists, and the detail with every criterion."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.core.schemas import AuditOut
from app.models.screening import CriterionOutcome, CriterionType, ScreeningStatus, Suggestion


class ScreeningOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    job_id: int
    job_code: str
    status: ScreeningStatus
    score: Decimal | None          # out of 100, when DONE
    pass_mark: int | None          # the job's, as used
    suggestion: Suggestion | None  # PASS / BELOW: a suggestion, a person decides
    reason: str | None             # why there's no score (UNREADABLE, NO_CRITERIA, FAILED)
    model: str | None              # the AI model that read the CV
    attempts: int
    next_attempt_at: datetime | None  # when a PENDING one will be tried
    completed_at: datetime | None


class ScreeningResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    resume_criteria_id: int
    category: str
    question: str
    type: CriterionType
    expected_min: Decimal | None
    expected_max: Decimal | None
    expected_yes_no: bool | None
    expected_answer: str | None
    weightage: int | None
    outcome: CriterionOutcome  # MET, PARTLY_MET, NOT_MET, NOT_FOUND (check by hand), NOT_REQUIRED
    found: str | None          # what the CV showed
    evidence: str | None       # the quote from the CV (names and contacts removed)
    note: str | None           # e.g. "above range (12)"
    points: Decimal


class ScreeningDetailOut(ScreeningOut):
    results: list[ScreeningResultOut]
