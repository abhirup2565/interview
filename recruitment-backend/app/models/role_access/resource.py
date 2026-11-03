from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import AuditMixin
from app.core.database import Base


class Resource(AuditMixin, Base):
    __tablename__ = "resources"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    resource_code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    resource_description: Mapped[str | None] = mapped_column(String(255))
