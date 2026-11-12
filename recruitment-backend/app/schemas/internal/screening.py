"""What the Screening service needs to screen one application's CV."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from app.models.application import Application
from app.models.question_bank import SelectionCriteriaType
from app.schemas.job.job import build_resume_rows


class ScreeningJob(BaseModel):
    id: int
    job_code: str
    version: int
    title: str
    # The score (out of 100) a CV needs to be suggested as PASS; None on versions from before
    # pass marks existed (then Screening shows the score only).
    resume_pass_mark: int | None


class ScreeningCriterion(BaseModel):
    """One resume criterion with the job's expected answer (see ExpectedAnswerMixin)."""

    resume_criteria_id: int
    category: str
    question: str
    type: SelectionCriteriaType
    expected_min: Decimal | None
    expected_max: Decimal | None
    expected_yes_no: bool | None
    expected_answer: str | None
    weightage: int | None


class ScreeningCandidate(BaseModel):
    """Only so Screening can remove these from the CV text before sending it to the model."""

    first_name: str
    last_name: str
    email: str
    phone: str


class ScreeningInput(BaseModel):
    application_id: int
    received_at: datetime
    cv_key: str
    cv_filename: str
    job: ScreeningJob
    criteria: list[ScreeningCriterion]  # in the group's order; only those the job has set
    candidate: ScreeningCandidate

    @classmethod
    def build(cls, application: Application) -> "ScreeningInput":
        job, candidate = application.job, application.candidate
        return cls(
            application_id=application.id,
            received_at=application.received_at,
            cv_key=application.cv_key,
            cv_filename=application.cv_filename,
            job=ScreeningJob(id=job.id, job_code=job.job_code, version=job.version, title=job.title,
                             resume_pass_mark=job.resume_pass_mark),
            criteria=[
                ScreeningCriterion(
                    resume_criteria_id=row.resume_criteria_id, category=row.category, question=row.question,
                    type=row.type, expected_min=row.expected_min, expected_max=row.expected_max,
                    expected_yes_no=row.expected_yes_no, expected_answer=row.expected_answer, weightage=row.weightage,
                )
                for row in build_resume_rows(job)
                if row.is_set
            ],
            candidate=ScreeningCandidate(first_name=candidate.first_name, last_name=candidate.last_name,
                                         email=candidate.email, phone=candidate.phone),
        )
