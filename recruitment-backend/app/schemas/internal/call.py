"""What a screening call needs about one application: given to comms_and_voice (to brief the AI
interviewer and address the invitation) and to Screening (to analyse the call's transcript)."""

from decimal import Decimal

from pydantic import BaseModel

from app.models.application import Application
from app.models.job import WorkMode
from app.models.question_bank import SelectionCriteriaType


class CallJob(BaseModel):
    id: int
    job_code: str
    version: int
    title: str
    work_mode: WorkMode
    location: str | None
    working_days: int


class CallCriterion(BaseModel):
    """A selection criterion with the job's expected answer (see ExpectedAnswerMixin). Every one
    is given to the bot; the transcript's analysis scores them by the usual rules."""

    selection_criteria_id: int
    question: str
    type: SelectionCriteriaType
    expected_min: Decimal | None
    expected_max: Decimal | None
    expected_yes_no: bool | None
    expected_answer: str | None
    weightage: int | None


class CallQuestion(BaseModel):
    """A question of the job's question group, to ask the candidate. `job_answer` is the job's own
    answer, if it has one (e.g. "What is your expected annual CTC?" → "18 to 30 LPA"): what the
    bot may tell a candidate who asks about it."""

    question_id: int
    question: str
    category: str
    job_answer: str | None


class CallCandidate(BaseModel):
    first_name: str
    last_name: str
    email: str  # where the invitation goes
    phone: str


class CallInput(BaseModel):
    application_id: int
    job: CallJob
    selection_criteria: list[CallCriterion]  # all of the job's, in its order
    questions: list[CallQuestion]            # the question group's, in group order
    candidate: CallCandidate

    @classmethod
    def build(cls, application: Application) -> "CallInput":
        job, candidate = application.job, application.candidate
        answers = {row.question_id: row.answer for row in job.question_answers}
        group_items = job.question_group.questions if job.question_group else []
        return cls(
            application_id=application.id,
            job=CallJob(id=job.id, job_code=job.job_code, version=job.version, title=job.title,
                        work_mode=job.work_mode, location=job.location, working_days=job.working_days),
            selection_criteria=[
                CallCriterion(
                    selection_criteria_id=row.selection_criteria_id, question=row.selection_criteria.question,
                    type=row.selection_criteria.type, expected_min=row.expected_min, expected_max=row.expected_max,
                    expected_yes_no=row.expected_yes_no, expected_answer=row.expected_answer, weightage=row.weightage,
                )
                for row in job.selection_criteria
            ],
            questions=[
                CallQuestion(question_id=item.question.id, question=item.question.question,
                             category=item.question.category.category, job_answer=answers.get(item.question.id))
                for item in group_items
            ],
            candidate=CallCandidate(first_name=candidate.first_name, last_name=candidate.last_name,
                                    email=candidate.email, phone=candidate.phone),
        )
