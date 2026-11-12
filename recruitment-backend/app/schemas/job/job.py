from datetime import datetime
from decimal import Decimal
from pathlib import PurePath
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, StringConstraints, model_validator
from sqlalchemy.orm import Session

from app.core.schemas import AuditOut
from app.models.authorisation import AuthorisationStatus
from app.models.job import Job, JobAuthorisationHistory, WorkMode
from app.models.question_bank import SelectionCriteriaType
from app.schemas.authorisation.request import Comment, RequestOut, build_request_outs, user_names
from app.schemas.question_bank.question_bank import require_some
from app.schemas.role_access.common import Code
from app.services.job import CriteriaInput, ResumeCriteriaInput, state_for

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Location = Annotated[str, StringConstraints(strip_whitespace=True, max_length=150)]
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Vacancy = Annotated[int, Field(ge=1, le=10000)]
WorkingDays = Annotated[int, Field(ge=1, le=7)]
PassMark = Annotated[int, Field(ge=1, le=100)]
ExpectedAnswer = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]


class JobCreate(BaseModel):
    title: Title
    salary_min: Money
    salary_max: Money
    vacancy: Vacancy
    working_days: WorkingDays
    work_mode: WorkMode
    location: Location | None = None
    question_group_id: PositiveInt | None = None
    resume_criteria_group_id: PositiveInt | None = None
    resume_pass_mark: PassMark | None = None
    # Defaults to JOB_DEFAULT_AUTHORISATION_TEMPLATE (JOB_PUBLISH).
    authorisation_template_code: Code | None = None

    @model_validator(mode="after")
    def check_salary(self):
        if self.salary_min > self.salary_max:
            raise ValueError("salary_min can't be more than salary_max")
        return self


class JobUpdate(BaseModel):
    """Only the fields sent are changed. location, the two group ids and the pass mark can be set to null."""

    title: Title | None = None
    salary_min: Money | None = None
    salary_max: Money | None = None
    vacancy: Vacancy | None = None
    working_days: WorkingDays | None = None
    work_mode: WorkMode | None = None
    location: Location | None = None
    question_group_id: PositiveInt | None = None
    resume_criteria_group_id: PositiveInt | None = None
    resume_pass_mark: PassMark | None = None
    authorisation_template_code: Code | None = None

    @model_validator(mode="after")
    def check_fields(self):
        require_some(
            self, "title", "salary_min", "salary_max", "vacancy", "working_days", "work_mode",
            "authorisation_template_code",
        )
        if self.salary_min is not None and self.salary_max is not None and self.salary_min > self.salary_max:
            raise ValueError("salary_min can't be more than salary_max")
        return self


class ExpectedValues(BaseModel):
    """The job's expected answer for one criterion (which fields count depends on its type)."""

    expected_min: Annotated[Decimal, Field(max_digits=12, decimal_places=2)] | None = None
    expected_max: Annotated[Decimal, Field(max_digits=12, decimal_places=2)] | None = None
    expected_yes_no: bool | None = None
    expected_answer: ExpectedAnswer | None = None
    weightage: Annotated[int, Field(ge=1, le=100)] | None = None


class CriteriaItem(ExpectedValues):
    selection_criteria_id: PositiveInt

    def to_input(self) -> CriteriaInput:
        return CriteriaInput(**self.model_dump())


class CriteriaReplace(BaseModel):
    items: list[CriteriaItem] = Field(max_length=100)


class ResumeCriteriaItem(ExpectedValues):
    resume_criteria_id: PositiveInt

    def to_input(self) -> ResumeCriteriaInput:
        return ResumeCriteriaInput(**self.model_dump())


class ResumeCriteriaReplace(BaseModel):
    items: list[ResumeCriteriaItem] = Field(max_length=200)


class ReasonBody(BaseModel):
    reason: Comment | None = None


class JobStatusOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str


# ---------- Output ----------

class JobSummaryOut(AuditOut):
    id: int
    job_code: str
    version: int
    title: str
    status: JobStatusOut
    work_mode: WorkMode
    location: str | None
    vacancy: int
    salary_min: Decimal
    salary_max: Decimal
    has_jd: bool
    authorisation_template_code: str

    @classmethod
    def fields_of(cls, job: Job) -> dict:
        return dict(
            id=job.id,
            job_code=job.job_code,
            version=job.version,
            title=job.title,
            status=JobStatusOut.model_validate(job.status),
            work_mode=job.work_mode,
            location=job.location,
            vacancy=job.vacancy,
            salary_min=job.salary_min,
            salary_max=job.salary_max,
            has_jd=bool(job.jd_path),
            authorisation_template_code=job.authorisation_template.code,
            created_by=job.created_by,
            created_at=job.created_at,
            modified_by=job.modified_by,
            modified_at=job.modified_at,
        )

    @classmethod
    def build(cls, job: Job) -> "JobSummaryOut":
        return cls(**cls.fields_of(job))


class QuestionGroupRef(BaseModel):
    id: int
    code: str


class JobCriteriaOut(BaseModel):
    selection_criteria_id: int
    question: str
    type: SelectionCriteriaType
    expected_min: Decimal | None
    expected_max: Decimal | None
    expected_yes_no: bool | None
    expected_answer: str | None
    weightage: int | None


class JobResumeCriteriaOut(BaseModel):
    """One criterion of the job's resume criteria group, in group order. `is_set` is
    False until the job's expected answer for it is saved (needed before approval)."""

    resume_criteria_id: int
    question: str
    category: str
    type: SelectionCriteriaType
    is_set: bool
    expected_min: Decimal | None
    expected_max: Decimal | None
    expected_yes_no: bool | None
    expected_answer: str | None
    weightage: int | None


def build_resume_rows(job: Job) -> list[JobResumeCriteriaOut]:
    saved = {row.resume_criteria_id: row for row in job.resume_criteria}
    rows = []
    for item in job.resume_criteria_group.items if job.resume_criteria_group else []:
        criteria = item.criteria
        row = saved.get(criteria.id)
        rows.append(
            JobResumeCriteriaOut(
                resume_criteria_id=criteria.id,
                question=criteria.question,
                category=criteria.category.category,
                type=criteria.type,
                is_set=row is not None,
                expected_min=row.expected_min if row else None,
                expected_max=row.expected_max if row else None,
                expected_yes_no=row.expected_yes_no if row else None,
                expected_answer=row.expected_answer if row else None,
                weightage=row.weightage if row else None,
            )
        )
    return rows


class JobOut(JobSummaryOut):
    working_days: int
    # Questions are only attached to the job; answers come from elsewhere.
    question_group: QuestionGroupRef | None
    selection_criteria: list[JobCriteriaOut]
    resume_criteria_group: QuestionGroupRef | None
    resume_criteria: list[JobResumeCriteriaOut]
    resume_pass_mark: int | None  # the resume score a CV needs to be suggested as PASS
    jd_filename: str | None
    authorisation_request_id: int | None
    is_editable: bool
    # What the job's status allows (edit, submit, withdraw, publish, hold, resume,
    # cancel, create_new_version). The user's permissions are checked separately.
    allowed_actions: list[str]

    @classmethod
    def build(cls, job: Job) -> "JobOut":
        state = state_for(job)
        return cls(
            **cls.fields_of(job),
            working_days=job.working_days,
            question_group=QuestionGroupRef(id=job.question_group.id, code=job.question_group.code)
            if job.question_group
            else None,
            selection_criteria=[
                JobCriteriaOut(
                    selection_criteria_id=item.selection_criteria_id,
                    question=item.selection_criteria.question,
                    type=item.selection_criteria.type,
                    expected_min=item.expected_min,
                    expected_max=item.expected_max,
                    expected_yes_no=item.expected_yes_no,
                    expected_answer=item.expected_answer,
                    weightage=item.weightage,
                )
                for item in job.selection_criteria
            ],
            resume_criteria_group=QuestionGroupRef(id=job.resume_criteria_group.id, code=job.resume_criteria_group.code)
            if job.resume_criteria_group
            else None,
            resume_criteria=build_resume_rows(job),
            resume_pass_mark=job.resume_pass_mark,
            jd_filename=PurePath(job.jd_path).name if job.jd_path else None,
            authorisation_request_id=job.authorisation_request_id,
            is_editable=state.is_editable,
            allowed_actions=state.allowed_actions(),
        )


class JobHistoryOut(BaseModel):
    """One approval attempt, with the request's step decisions."""

    id: int
    outcome: AuthorisationStatus
    outcome_comment: str | None
    submitted_by: str | None
    submitted_by_name: str | None
    submitted_at: datetime
    completed_at: datetime | None
    request: RequestOut


def build_history_outs(db: Session, rows: list[JobAuthorisationHistory]) -> list[JobHistoryOut]:
    requests = build_request_outs(db, [row.authorisation_request for row in rows], {})
    names = user_names(db, {row.created_by for row in rows})
    return [
        JobHistoryOut(
            id=row.id,
            outcome=row.outcome,
            outcome_comment=row.outcome_comment,
            submitted_by=row.created_by,
            submitted_by_name=names.get(row.created_by or ""),
            submitted_at=row.created_at,
            completed_at=row.completed_at,
            request=request,
        )
        for row, request in zip(rows, requests)
    ]
