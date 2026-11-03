"""Session rows behind the tokens. Methods that change data do not commit;
callers wrap them in `transaction(...)` together with their own changes."""

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit_mixin import utc_now
from app.core.config import settings
from app.models.auth.user_session import UserSession
from app.models.user.user import User


def new_jti() -> str:
    return uuid.uuid4().hex


class SessionService:
    def __init__(self, db: Session):
        self.db = db

    def create(self, employee_id: str) -> UserSession:
        session = UserSession(
            session_id=str(uuid.uuid4()),
            employee_id=employee_id,
            refresh_jti=new_jti(),
            expires_at=utc_now() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            is_active=True,
        )
        # No token exists yet during sign-in, so name the user explicitly.
        session.set_audit_mixin_on_create(employee_id)
        self.db.add(session)
        return session

    def get(self, session_id: str, for_update: bool = False) -> UserSession | None:
        query = select(UserSession).where(UserSession.session_id == session_id)
        if for_update:
            query = query.with_for_update()
        return self.db.scalar(query)

    def is_valid(self, session_id: str, employee_id: str) -> bool:
        """Active, unexpired session that belongs to an active user."""
        found = self.db.scalar(
            select(UserSession.id)
            .join(User, User.employee_id == UserSession.employee_id)
            .where(
                UserSession.session_id == session_id,
                UserSession.employee_id == employee_id,
                UserSession.is_active.is_(True),
                UserSession.expires_at > utc_now(),
                User.is_active.is_(True),
            )
        )
        return found is not None

    def rotate_refresh_jti(self, session: UserSession, user_id: str) -> str:
        session.refresh_jti = new_jti()
        session.set_audit_mixin_on_update(user_id)
        return session.refresh_jti

    def revoke(self, session: UserSession, user_id: str | None = None) -> None:
        if session.is_active:
            session.is_active = False
            session.revoked_at = utc_now()
            session.set_audit_mixin_on_update(user_id)

    def revoke_all(self, employee_id: str, except_session_id: str | None = None) -> int:
        """Revoke every active session of the user (optionally keeping one)."""
        query = select(UserSession).where(
            UserSession.employee_id == employee_id, UserSession.is_active.is_(True)
        )
        if except_session_id is not None:
            query = query.where(UserSession.session_id != except_session_id)
        sessions = list(self.db.scalars(query))
        for session in sessions:
            self.revoke(session)
        return len(sessions)
