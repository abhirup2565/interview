import hmac

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import ConflictException, NotFoundException
from app.models.user.user import User


class UserService:
    def __init__(self, db: Session, actor_id: str | None = None):
        self.db = db
        self.actor_id = actor_id  # employee_id written to the audit columns

    def create_user(self, name: str, employee_id: str, password: str) -> User:
        if self.find_user(employee_id) is not None:
            raise ConflictException(f"User with employee ID {employee_id} already exists")
        user = User(name=name, employee_id=employee_id, password=password, is_active=True)
        user.set_audit_mixin_on_create(self.actor_id)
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

    def list_users(self, skip: int = 0, limit: int = 20) -> tuple[list[User], int]:
        total = self.db.scalar(select(func.count()).select_from(User)) or 0
        items = self.db.scalars(select(User).order_by(User.id).offset(skip).limit(limit)).all()
        return list(items), total

    def get_name(self, employee_id: str) -> str:
        return self.get_user(employee_id).name

    def revoke_user(self, employee_id: str) -> User:
        """Deactivate the user. Calling it again on an inactive user is a no-op."""
        user = self.get_user(employee_id)
        if user.is_active:
            with transaction(self.db):
                user.is_active = False
                user.set_audit_mixin_on_update(self.actor_id)
        return user

    def change_password(self, employee_id: str, new_password: str) -> None:
        user = self.get_user(employee_id)
        with transaction(self.db):
            user.password = new_password
            user.set_audit_mixin_on_update(self.actor_id)

    def authenticate(self, employee_id: str, password: str) -> User | None:
        """Return the user if the password matches (active or not), else None."""
        user = self.find_user(employee_id)
        if user is None:
            return None
        matches = hmac.compare_digest(user.password.encode("utf-8"), password.encode("utf-8"))
        return user if matches else None
