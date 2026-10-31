import hmac

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.user.user import User
from app.services.auth.session_service import SessionService


class UserService:
    def __init__(self, db: Session):
        self.db = db

    def create_user(self, name: str, employee_id: str, password: str) -> User:
        if self.find_user(employee_id) is not None:
            raise ConflictException(f"User with employee ID {employee_id} already exists")
        user = User(name=name, employee_id=employee_id, password=password, is_active=True)
        user.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(user)
        return user

    def find_user(self, employee_id: str) -> User | None:
        return self.db.scalar(select(User).where(User.employee_id == employee_id))

    def get_user(self, employee_id: str) -> User:
        user = self.find_user(employee_id)
        if user is None:
            raise NotFoundException(f"User {employee_id} not found")
        return user

    def list_users(self, skip: int = 0, limit: int = 20, search: str | None = None) -> tuple[list[User], int]:
        """A page of users, optionally only those whose name or employee ID contains `search`."""
        query = select(User)
        if search:
            pattern = f"%{search}%"
            query = query.where(or_(User.name.ilike(pattern), User.employee_id.ilike(pattern)))
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        items = self.db.scalars(query.order_by(User.id).offset(skip).limit(limit)).all()
        return list(items), total

    def update_user(
        self,
        employee_id: str,
        name: str | None = None,
        is_active: bool | None = None,
        acting_employee_id: str | None = None,
    ) -> User:
        """Rename and/or activate/deactivate a user. Deactivating signs them out everywhere."""
        user = self.get_user(employee_id)
        if is_active is False and employee_id == acting_employee_id:
            raise BadRequestException("You cannot deactivate your own account")
        changed = False
        with transaction(self.db):
            if name is not None and name != user.name:
                user.name = name
                changed = True
            if is_active is not None and is_active != user.is_active:
                user.is_active = is_active
                changed = True
                if not is_active:
                    SessionService(self.db).revoke_all(employee_id)
            if changed:
                user.set_audit_mixin_on_update()
        return user

    def get_name(self, employee_id: str) -> str:
        return self.get_user(employee_id).name

    def revoke_user(self, employee_id: str) -> User:
        """Deactivate the user and sign them out everywhere. Safe to call again."""
        user = self.get_user(employee_id)
        with transaction(self.db):
            if user.is_active:
                user.is_active = False
                user.set_audit_mixin_on_update()
            SessionService(self.db).revoke_all(employee_id)
        return user

    def change_password(
        self, employee_id: str, new_password: str, keep_session_id: str | None = None
    ) -> None:
        """Change the password and sign the user out of every session except `keep_session_id`."""
        user = self.get_user(employee_id)
        with transaction(self.db):
            user.password = new_password
            user.set_audit_mixin_on_update()
            SessionService(self.db).revoke_all(employee_id, except_session_id=keep_session_id)

    def authenticate(self, employee_id: str, password: str) -> User | None:
        """Return the user if the password matches (active or not), else None."""
        user = self.find_user(employee_id)
        if user is None:
            return None
        matches = hmac.compare_digest(user.password.encode("utf-8"), password.encode("utf-8"))
        return user if matches else None
