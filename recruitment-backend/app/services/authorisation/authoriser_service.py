from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.authorisation import Authoriser
from app.models.user.user import User
from app.services.authorisation.usage import describe_usage


class AuthoriserService:
    """People who can approve steps."""

    def __init__(self, db: Session):
        self.db = db

    def list_authorisers(self, active_only: bool = False) -> list[Authoriser]:
        query = select(Authoriser).order_by(Authoriser.id)
        if active_only:
            query = query.where(Authoriser.is_active.is_(True))
        return list(self.db.scalars(query))

    def get_authoriser(self, authoriser_id: int) -> Authoriser:
        authoriser = self.db.get(Authoriser, authoriser_id)
        if authoriser is None:
            raise NotFoundException(f"Authoriser {authoriser_id} not found")
        return authoriser

    def find_by_employee(self, employee_id: str) -> Authoriser | None:
        return self.db.scalar(select(Authoriser).where(Authoriser.employee_id == employee_id))

    def create_authoriser(self, employee_id: str, department: str) -> Authoriser:
        user = self.db.scalar(select(User).where(User.employee_id == employee_id))
        if user is None:
            raise NotFoundException(f"User {employee_id} not found")
        if not user.is_active:
            raise BadRequestException(f"User {employee_id} is inactive and can't be an authoriser")
        if self.find_by_employee(employee_id) is not None:
            raise ConflictException(f"{user.name} ({employee_id}) is already an authoriser")

        authoriser = Authoriser(employee_id=employee_id, department=department.strip(), is_active=True)
        authoriser.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(authoriser)
        return authoriser

    def update_authoriser(
        self, authoriser_id: int, department: str | None = None, is_active: bool | None = None
    ) -> Authoriser:
        """Change the department and/or turn approving on or off. An inactive
        authoriser stays in templates but can't approve."""
        authoriser = self.get_authoriser(authoriser_id)
        with transaction(self.db):
            if department is not None:
                authoriser.department = department.strip()
            if is_active is not None:
                authoriser.is_active = is_active
            authoriser.set_audit_mixin_on_update()
        return authoriser

    def delete_authoriser(self, authoriser_id: int) -> None:
        """Delete the authoriser and their group memberships. Blocked while a
        template or an approval request names them."""
        authoriser = self.get_authoriser(authoriser_id)
        usage = describe_usage(self.db, authoriser_id=authoriser_id)
        if usage:
            raise ConflictException(
                f"{authoriser.user.name} can't be deleted: used in {usage}. Deactivate them instead."
            )
        with transaction(self.db):
            self.db.delete(authoriser)
