"""Candidates and their applications, as returned by the API (read-only: candidates are created
from application mails)."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.core.schemas import AuditOut
from app.models.application import Application
from app.models.candidate import Candidate, CandidateSource


class CandidateRef(BaseModel):
    id: int
    first_name: str
    last_name: str
    email: str
    phone: str


class ApplicationScreening(BaseModel):
    """The CV screening's outcome (from the Screening service). A suggestion: a person decides."""

    status: str                 # DONE, UNREADABLE, NO_CRITERIA, FAILED
    score: Decimal | None       # out of 100, when DONE
    pass_mark: int | None
    suggestion: str | None      # PASS / BELOW; None without a pass mark
    screened_at: datetime

    @classmethod
    def of(cls, application: Application) -> "ApplicationScreening | None":
        if application.screening_status is None:
            return None  # not screened yet
        return cls(status=application.screening_status, score=application.screening_score,
                   pass_mark=application.screening_pass_mark, suggestion=application.screening_suggestion,
                   screened_at=application.screened_at)


class ApplicationCall(BaseModel):
    """The screening call's analysis (from the Screening service). A suggestion: a person decides."""

    status: str              # DONE, NO_TRANSCRIPT, NO_CRITERIA, FAILED
    score: Decimal | None    # out of 100 over all selection criteria, when DONE
    complete: bool | None    # False: the candidate stopped early (part of the answers only)
    analysed_at: datetime

    @classmethod
    def of(cls, application: Application) -> "ApplicationCall | None":
        if application.call_status is None:
            return None  # no call analysed yet
        return cls(status=application.call_status, score=application.call_score,
                   complete=application.call_complete, analysed_at=application.call_analysed_at)


class ApplicationOut(AuditOut):
    id: int
    candidate: CandidateRef
    job_id: int
    job_code: str
    job_title: str
    job_version: int
    status: str           # code, e.g. RECEIVED
    status_name: str      # for display, e.g. Received
    cv_filename: str
    inbound_email_id: int
    received_at: datetime
    screening: ApplicationScreening | None  # None until the CV has been screened
    call: ApplicationCall | None            # None until a screening call has been analysed

    @classmethod
    def build(cls, application: Application) -> "ApplicationOut":
        c = application.candidate
        return cls(
            screening=ApplicationScreening.of(application),
            call=ApplicationCall.of(application),
            id=application.id,
            candidate=CandidateRef(id=c.id, first_name=c.first_name, last_name=c.last_name, email=c.email, phone=c.phone),
            job_id=application.job_id,
            job_code=application.job_code,
            job_title=application.job.title,
            job_version=application.job.version,
            status=application.status.code,
            status_name=application.status.name,
            cv_filename=application.cv_filename,
            inbound_email_id=application.inbound_email_id,
            received_at=application.received_at,
            created_by=application.created_by,
            created_at=application.created_at,
            modified_by=application.modified_by,
            modified_at=application.modified_at,
        )


class CandidateApplication(BaseModel):
    id: int
    job_id: int
    job_code: str
    job_title: str
    status: str
    status_name: str
    cv_filename: str
    received_at: datetime


class CandidateOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: str
    email: str
    phone: str
    source: CandidateSource
    applications: list[CandidateApplication]

    @classmethod
    def build(cls, candidate: Candidate) -> "CandidateOut":
        return cls(
            id=candidate.id,
            first_name=candidate.first_name,
            last_name=candidate.last_name,
            email=candidate.email,
            phone=candidate.phone,
            source=candidate.source,
            applications=[
                CandidateApplication(id=a.id, job_id=a.job_id, job_code=a.job_code, job_title=a.job.title,
                                     status=a.status.code, status_name=a.status.name,
                                     cv_filename=a.cv_filename, received_at=a.received_at)
                for a in candidate.applications
            ],
            created_by=candidate.created_by,
            created_at=candidate.created_at,
            modified_by=candidate.modified_by,
            modified_at=candidate.modified_at,
        )
