"""Who approves a step: one authoriser, or a group (any one member).

Shared by template steps and by the copies made for each approval run.
"""

from sqlalchemy import Boolean, CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, declared_attr, mapped_column, relationship

from app.models.authorisation.authoriser import Authoriser
from app.models.authorisation.authoriser_group import AuthoriserGroup


def step_target_constraints(prefix: str) -> tuple[CheckConstraint, ...]:
    """CHECK constraints for a step table. MySQL constraint names are per
    database, so each table passes its own prefix."""
    return (
        # Exactly one approver, matching is_group.
        CheckConstraint(
            "(is_group = 1 AND authoriser_group_id IS NOT NULL AND authoriser_id IS NULL)"
            " OR (is_group = 0 AND authoriser_id IS NOT NULL AND authoriser_group_id IS NULL)",
            name=f"ck_{prefix}_target",
        ),
        CheckConstraint("step_no > 0", name=f"ck_{prefix}_step_no"),
    )


class StepTargetMixin:
    step_no: Mapped[int]
    is_group: Mapped[bool] = mapped_column(Boolean)
    # RESTRICT: a group or authoriser used by a step can't be deleted. (MySQL
    # also doesn't allow CHECK constraints on columns whose foreign key
    # cascades or sets null.)
    authoriser_group_id: Mapped[int | None] = mapped_column(
        ForeignKey("authoriser_groups.id", ondelete="RESTRICT"), default=None, index=True
    )
    authoriser_id: Mapped[int | None] = mapped_column(
        ForeignKey("authorisers.id", ondelete="RESTRICT"), default=None, index=True
    )

    @declared_attr
    def authoriser_group(cls) -> Mapped[AuthoriserGroup | None]:
        return relationship(AuthoriserGroup)

    @declared_attr
    def authoriser(cls) -> Mapped[Authoriser | None]:
        return relationship(Authoriser)
