"""The points per answer, and the score. Our rules, in plain code: the AI model only *reads* the
CV (what it shows for each criterion, with a quote), and this decides what that's worth, the
same way every time.

Every criterion that scores has a weightage, and a job's weightages add up to 100:

    WEIGHTED  FULL     shown with evidence and matching the expected answer   → all its weightage
              PARTIAL  shown, but not the expected specifics, or only listed  → half
              NONE     not found                                              → 0  (NOT_FOUND)
    RANGE     a number ≥ min (above max is still full, with a note)           → all its weightage
              below min → 0 (NOT_MET);  no number found → 0 (NOT_FOUND)
    YES_NO    expecting yes: "yes" → all;  "no" → 0 (NOT_MET);  unknown → 0 (NOT_FOUND)
              expecting no: "not required": shown, never counts (NOT_REQUIRED, no weightage)

"Not found" is never treated as "no": it's 0 points, shown so a person can check.

The score is the points out of the weightages there are (normally 100). Job versions from before
range and yes criteria took a weightage have fewer weightages; their score is scaled up to 100.
The suggestion is PASS at or above the job's pass mark, else BELOW; none without a pass mark.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from app.models.screening import CriterionOutcome, CriterionType, Suggestion

Level = Literal["FULL", "PARTIAL", "NONE"]
Answer = Literal["yes", "no", "unknown"]
TWO_PLACES = Decimal("0.01")


@dataclass(frozen=True)
class Criterion:
    """One resume criterion with the job's expected answer (from Recruitment's screening input)."""

    resume_criteria_id: int
    category: str
    question: str
    type: CriterionType
    expected_min: Decimal | None = None
    expected_max: Decimal | None = None
    expected_yes_no: bool | None = None
    expected_answer: str | None = None
    weightage: int | None = None

    @classmethod
    def from_input(cls, item: dict) -> "Criterion":
        def dec(value):
            return None if value is None else Decimal(str(value))

        return cls(
            resume_criteria_id=item["resume_criteria_id"], category=item["category"], question=item["question"],
            type=CriterionType(item["type"]), expected_min=dec(item.get("expected_min")),
            expected_max=dec(item.get("expected_max")), expected_yes_no=item.get("expected_yes_no"),
            expected_answer=item.get("expected_answer"), weightage=item.get("weightage"),
        )


@dataclass(frozen=True)
class Reading:
    """What the CV shows for one criterion, as the model read it. Only the field for the
    criterion's type counts: `level` (weighted), `value` (range) or `answer` (yes/no)."""

    level: Level | None = None
    value: Decimal | None = None
    answer: Answer | None = None
    found: str | None = None     # a short description, e.g. "6 years", "PyTorch in a role"
    evidence: str | None = None  # an exact quote from the CV (checked before scoring)

    def without_evidence(self) -> "Reading":
        """The same criterion treated as not found: used when the quote isn't in the CV."""
        return Reading(level="NONE", value=None, answer="unknown", found=None, evidence=None)


@dataclass(frozen=True)
class Scored:
    outcome: CriterionOutcome
    points: Decimal
    found: str | None
    evidence: str | None
    note: str | None = None


def _points(weightage: int | None, share: Decimal = Decimal(1)) -> Decimal:
    return (Decimal(weightage or 0) * share).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _number(value: Decimal) -> str:
    return format(value.normalize(), "f")


def score_criterion(criterion: Criterion, reading: Reading) -> Scored:
    found, evidence = reading.found, reading.evidence

    if criterion.type == CriterionType.WEIGHTED:
        if reading.level == "FULL":
            return Scored(CriterionOutcome.MET, _points(criterion.weightage), found, evidence)
        if reading.level == "PARTIAL":
            return Scored(CriterionOutcome.PARTLY_MET, _points(criterion.weightage, Decimal("0.5")), found, evidence)
        return Scored(CriterionOutcome.NOT_FOUND, Decimal("0.00"), None, None)

    if criterion.type == CriterionType.RANGE:
        if reading.value is None:
            return Scored(CriterionOutcome.NOT_FOUND, Decimal("0.00"), None, None)
        value = reading.value
        if criterion.expected_min is not None and value < criterion.expected_min:
            return Scored(CriterionOutcome.NOT_MET, Decimal("0.00"), found, evidence, f"below range ({_number(value)})")
        note = None
        if criterion.expected_max is not None and value > criterion.expected_max:
            note = f"above range ({_number(value)})"  # still full points: over the maximum isn't a reason to fail
        return Scored(CriterionOutcome.MET, _points(criterion.weightage), found, evidence, note)

    # YES_NO
    if criterion.expected_yes_no is False:
        # "No" means not required: shown for information, never counted for or against.
        shown = reading.answer if reading.answer in ("yes", "no") else None
        return Scored(CriterionOutcome.NOT_REQUIRED, Decimal("0.00"), found if shown else None,
                      evidence if shown else None)
    if reading.answer == "yes":
        return Scored(CriterionOutcome.MET, _points(criterion.weightage), found, evidence)
    if reading.answer == "no":
        return Scored(CriterionOutcome.NOT_MET, Decimal("0.00"), found, evidence)
    return Scored(CriterionOutcome.NOT_FOUND, Decimal("0.00"), None, None)


def total_score(criteria: list[Criterion], scored: list[Scored]) -> Decimal | None:
    """Points out of 100. None when no criterion has a weightage (nothing to score)."""
    weights = sum(criterion.weightage or 0 for criterion in criteria)
    if weights == 0:
        return None
    points = sum((item.points for item in scored), Decimal(0))
    return (points * 100 / weights).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def suggest(score: Decimal | None, pass_mark: int | None) -> Suggestion | None:
    """PASS at or above the pass mark. A suggestion only: a person decides."""
    if score is None or pass_mark is None:
        return None
    return Suggestion.PASS if score >= pass_mark else Suggestion.BELOW
