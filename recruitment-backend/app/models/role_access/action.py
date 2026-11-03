from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import AuditMixin
from app.core.database import Base


class Action(AuditMixin, Base):
    __tablename__ = "actions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    action_code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
