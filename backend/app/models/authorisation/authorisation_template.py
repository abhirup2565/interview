from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.authorisation.authorisation_template_step import AuthorisationTemplateStep


class AuthorisationTemplate(AuditMixin, Base):
    """An ordered approval chain, e.g. JOB_PUBLISH: HR managers → finance managers → PMO."""

    __tablename__ = "authorisation_templates"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(String(255), default=None)

    steps: Mapped[list[AuthorisationTemplateStep]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by=AuthorisationTemplateStep.step_no,
    )
