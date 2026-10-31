from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.authorisation.step_target import StepTargetMixin, step_target_constraints


class AuthorisationTemplateStep(StepTargetMixin, AuditMixin, Base):
    """One step of a template, approved by one authoriser or by a group."""

    __tablename__ = "authorisation_template_steps"
    __table_args__ = (
        UniqueConstraint("authorisation_template_id", "step_no", name="uq_template_step_no"),
        *step_target_constraints("template_step"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Deleting a template removes its steps.
    authorisation_template_id: Mapped[int] = mapped_column(
        ForeignKey("authorisation_templates.id", ondelete="CASCADE")
    )
    step_no: Mapped[int] = mapped_column()
