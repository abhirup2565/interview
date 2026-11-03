"""What a job expects for one criterion. Shared by selection criteria and resume criteria.

Which columns are filled depends on the criterion's type:
RANGE -> expected_min/expected_max, YES_NO -> expected_yes_no,
WEIGHTED -> expected_answer and weightage. The service checks that (the type lives
in another table); the database checks the ranges below.
"""

from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Numeric, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column


def expected_answer_constraints(prefix: str) -> tuple[CheckConstraint, ...]:
    """MySQL constraint names are per database, so each table passes its own prefix."""
    return (
        CheckConstraint(
            "expected_min IS NULL OR expected_max IS NULL OR expected_min <= expected_max",
            name=f"ck_{prefix}_range",
        ),
        CheckConstraint("weightage IS NULL OR weightage BETWEEN 1 AND 100", name=f"ck_{prefix}_weightage"),
    )


class ExpectedAnswerMixin:
    expected_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    expected_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    expected_yes_no: Mapped[bool | None] = mapped_column(Boolean, default=None)
    expected_answer: Mapped[str | None] = mapped_column(String(255), default=None)
    weightage: Mapped[int | None] = mapped_column(SmallInteger, default=None)
