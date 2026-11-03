"""Plain inputs for JobService, so it doesn't depend on the API schemas."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass
class CriteriaInput:
    selection_criteria_id: int
    expected_min: Decimal | None = None
    expected_max: Decimal | None = None
    expected_yes_no: bool | None = None
    expected_answer: str | None = None
    weightage: int | None = None


@dataclass
class ResumeCriteriaInput:
    """The job's expected answer for one criterion of its resume criteria group."""

    resume_criteria_id: int
    expected_min: Decimal | None = None
    expected_max: Decimal | None = None
    expected_yes_no: bool | None = None
    expected_answer: str | None = None
    weightage: int | None = None
