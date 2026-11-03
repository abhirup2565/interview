from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.authorisation.authoriser import Authoriser


class AuthoriserGroupMember(AuditMixin, Base):
    __tablename__ = "authoriser_group_members"
    __table_args__ = (UniqueConstraint("authoriser_group_id", "authoriser_id", name="uq_group_authoriser"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Deleting a group or an authoriser removes the membership.
    authoriser_group_id: Mapped[int] = mapped_column(ForeignKey("authoriser_groups.id", ondelete="CASCADE"))
    authoriser_id: Mapped[int] = mapped_column(ForeignKey("authorisers.id", ondelete="CASCADE"), index=True)

    authoriser: Mapped[Authoriser] = relationship(lazy="joined")
