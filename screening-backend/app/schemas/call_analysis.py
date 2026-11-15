"""Call analyses as the API returns them: a summary for lists, and the detail with every answer."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.core.schemas import AuditOut
from app.models.call_analysis import AnswerKind, CallAnalysisStatus
from app.models.screening import CriterionOutcome, CriterionType


class CallAnalysisOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invitation_id: int     # comms_and_voice's (its API has the transcript)
    application_id: int
    job_code: str
    call_ids: str          # comms_and_voice's call ids, e.g. "3,5"
    complete: bool         # False: the candidate stopped early, part of the answers only
    end_reason: str
    status: CallAnalysisStatus
    score: Decimal | None  # out of 100 over all selection criteria, when DONE
    reason: str | None     # why there's no score
    model: str | None
    attempts: int
    next_attempt_at: datetime | None
    completed_at: datetime | None


class CallAnswerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: AnswerKind       # CRITERION (scored) or QUESTION (the answer only)
    item_id: int
    question: str
    type: CriterionType | None
    expected_min: Decimal | None
    expected_max: Decimal | None
    expected_yes_no: bool | None
    expected_answer: str | None
    weightage: int | None
    outcome: CriterionOutcome | None
    points: Decimal | None
    note: str | None
    answer: str | None     # what the candidate said, in short
    evidence: str | None   # the candidate's exact words


class CallAnalysisDetailOut(CallAnalysisOut):
    answers: list[CallAnswerOut]
