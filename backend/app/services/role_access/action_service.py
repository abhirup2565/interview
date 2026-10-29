from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import ConflictException, NotFoundException
from app.models.role_access.action import Action


class ActionService:
    def __init__(self, db: Session, actor_id: str | None = None):
        self.db = db
        self.actor_id = actor_id  # employee_id written to the audit columns

    def list_all(self) -> list[Action]:
        return list(self.db.scalars(select(Action).order_by(Action.id)))

    def get_action(self, action_id: int) -> Action:
        action = self.db.get(Action, action_id)
        if action is None:
            raise NotFoundException(f"Action {action_id} not found")
        return action

    def get_action_code(self, action_id: int) -> str:
        return self.get_action(action_id).action_code

    def get_by_code(self, action_code: str) -> Action | None:
        return self.db.scalar(select(Action).where(Action.action_code == action_code))

    def create_action(self, action_code: str) -> Action:
        self._ensure_code_free(action_code)
        action = Action(action_code=action_code)
        action.set_audit_mixin_on_create(self.actor_id)
        with transaction(self.db):
            self.db.add(action)
        return action

    def update_action(self, action_id: int, action_code: str) -> Action:
        action = self.get_action(action_id)
        if action_code != action.action_code:
            self._ensure_code_free(action_code, exclude_id=action_id)
        with transaction(self.db):
            action.action_code = action_code
            action.set_audit_mixin_on_update(self.actor_id)
        return action

    def delete_action(self, action_id: int) -> None:
        """Delete the action; permissions that use it are removed by the DB cascade."""
        action = self.get_action(action_id)
        with transaction(self.db):
            self.db.delete(action)

    def _ensure_code_free(self, action_code: str, exclude_id: int | None = None) -> None:
        query = select(Action.id).where(Action.action_code == action_code)
        if exclude_id is not None:
            query = query.where(Action.id != exclude_id)
        if self.db.scalar(query) is not None:
            raise ConflictException(f"Action {action_code} already exists")
