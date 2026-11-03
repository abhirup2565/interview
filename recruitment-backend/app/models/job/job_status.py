from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import AuditMixin
from app.core.database import Base


class JobStatus(AuditMixin, Base):
    """Lookup of job states. Rows are seeded; code matches JobStatusCode, name is for display."""

    __tablename__ = "job_statuses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(50))
