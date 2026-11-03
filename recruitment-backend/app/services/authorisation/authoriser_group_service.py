from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import ConflictException, NotFoundException
from app.models.authorisation import Authoriser, AuthoriserGroup, AuthoriserGroupMember
from app.models.user.user import User
from app.services.authorisation.authoriser_service import AuthoriserService
from app.services.authorisation.usage import describe_usage

UNSET: Any = object()


def normalize_code(code: str) -> str:
    return code.strip().upper()


class AuthoriserGroupService:
    """Groups of authorisers. Any one active member can approve a group step."""

    def __init__(self, db: Session):
        self.db = db
        self.authorisers = AuthoriserService(db)

    def list_groups(self) -> list[AuthoriserGroup]:
        return list(self.db.scalars(select(AuthoriserGroup).order_by(AuthoriserGroup.code)))

    def get_group(self, group_id: int) -> AuthoriserGroup:
        group = self.db.get(AuthoriserGroup, group_id)
        if group is None:
            raise NotFoundException(f"Authoriser group {group_id} not found")
        return group

    def get_by_code(self, code: str) -> AuthoriserGroup | None:
        return self.db.scalar(select(AuthoriserGroup).where(AuthoriserGroup.code == normalize_code(code)))

    def create_group(self, code: str, description: str | None = None) -> AuthoriserGroup:
        code = normalize_code(code)
        self._ensure_code_free(code)
        group = AuthoriserGroup(code=code, description=description)
        group.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(group)
        return group

    def update_group(self, group_id: int, code: str | None = None, description: str | None = UNSET) -> AuthoriserGroup:
        """Rename and/or change the description (pass description=None to clear it)."""
        group = self.get_group(group_id)
        if code is not None:
            code = normalize_code(code)
            if code != group.code:
                self._ensure_code_free(code, exclude_id=group_id)
        with transaction(self.db):
            if code is not None:
                group.code = code
            if description is not UNSET:
                group.description = description
            group.set_audit_mixin_on_update()
        return group

    def delete_group(self, group_id: int) -> None:
        """Delete the group and its memberships. Blocked while a template or request uses it."""
        group = self.get_group(group_id)
        usage = describe_usage(self.db, group_id=group_id)
        if usage:
            raise ConflictException(f"Group {group.code} can't be deleted: used in {usage}")
        with transaction(self.db):
            self.db.delete(group)

    # ---------- Members ----------

    def add_member(self, group_id: int, authoriser_id: int) -> AuthoriserGroupMember:
        group = self.get_group(group_id)
        authoriser = self.authorisers.get_authoriser(authoriser_id)
        if self._find_member(group_id, authoriser_id) is not None:
            raise ConflictException(f"{authoriser.user.name} is already in {group.code}")
        member = AuthoriserGroupMember(authoriser_group_id=group_id, authoriser_id=authoriser_id)
        member.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(member)
        self.db.refresh(group)
        return member

    def remove_member(self, group_id: int, authoriser_id: int) -> None:
        group = self.get_group(group_id)
        member = self._find_member(group_id, authoriser_id)
        if member is None:
            raise NotFoundException(f"Authoriser {authoriser_id} is not in {group.code}")
        with transaction(self.db):
            self.db.delete(member)
        self.db.refresh(group)

    def active_member_employee_ids(self, group_id: int) -> list[str]:
        """Employees who can approve for the group right now: active authorisers who are active users."""
        return list(
            self.db.scalars(
                select(Authoriser.employee_id)
                .join(AuthoriserGroupMember, AuthoriserGroupMember.authoriser_id == Authoriser.id)
                .join(User, User.employee_id == Authoriser.employee_id)
                .where(
                    AuthoriserGroupMember.authoriser_group_id == group_id,
                    Authoriser.is_active.is_(True),
                    User.is_active.is_(True),
                )
                .order_by(Authoriser.employee_id)
            )
        )

    # ---------- Helpers ----------

    def _find_member(self, group_id: int, authoriser_id: int) -> AuthoriserGroupMember | None:
        return self.db.scalar(
            select(AuthoriserGroupMember).where(
                AuthoriserGroupMember.authoriser_group_id == group_id,
                AuthoriserGroupMember.authoriser_id == authoriser_id,
            )
        )

    def _ensure_code_free(self, code: str, exclude_id: int | None = None) -> None:
        query = select(AuthoriserGroup.id).where(AuthoriserGroup.code == code)
        if exclude_id is not None:
            query = query.where(AuthoriserGroup.id != exclude_id)
        if self.db.scalar(query) is not None:
            raise ConflictException(f"Authoriser group {code} already exists")
