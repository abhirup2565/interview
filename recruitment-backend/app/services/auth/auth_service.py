from datetime import timezone

from sqlalchemy.orm import Session

from app.core.audit_mixin import utc_now
from app.core.config import settings
from app.core.database import transaction
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.security import create_access_token, create_refresh_token, decode_token
from app.models.auth.user_session import UserSession
from app.schemas.auth.auth import TokenPairOut
from app.services.auth.session_service import SessionService
from app.services.role_access.role_service import RoleService
from app.services.user.user_service import UserService


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.sessions = SessionService(db)

    def sign_in(self, employee_id: str, password: str) -> TokenPairOut:
        user = UserService(self.db).authenticate(employee_id, password)
        if user is None:
            raise UnauthorizedException("Invalid employee ID or password")
        if not user.is_active:
            raise ForbiddenException("User account is inactive")
        with transaction(self.db):
            session = self.sessions.create(user.employee_id)
        return self._token_pair(session)

    def refresh(self, refresh_token: str) -> TokenPairOut:
        """Swap a refresh token for a new token pair (the old refresh token stops working)."""
        claims = decode_token(refresh_token, "refresh")
        if claims is None:
            raise UnauthorizedException("Invalid or expired refresh token")
        employee_id, session_id = claims["sub"], claims["sid"]

        session = self.sessions.get(session_id, for_update=True)
        if session is None or session.employee_id != employee_id or not session.is_active:
            raise UnauthorizedException("Session expired or signed out")

        if session.refresh_jti != claims["jti"]:
            # An already-used refresh token came back: it may have been stolen,
            # so end the whole session.
            with transaction(self.db):
                self.sessions.revoke(session, employee_id)
            raise UnauthorizedException("Refresh token was already used; please sign in again")

        if not self.sessions.is_valid(session_id, employee_id):  # expired or user revoked
            raise UnauthorizedException("Session expired or signed out")

        with transaction(self.db):
            self.sessions.rotate_refresh_jti(session, employee_id)
        return self._token_pair(session)

    def sign_out(self, session_id: str) -> None:
        session = self.sessions.get(session_id, for_update=True)
        if session is not None:
            with transaction(self.db):
                self.sessions.revoke(session)

    def _token_pair(self, session: UserSession) -> TokenPairOut:
        remaining = session.expires_at.replace(tzinfo=timezone.utc) - utc_now().replace(tzinfo=timezone.utc)
        return TokenPairOut(
            access_token=create_access_token(
                session.employee_id, session.session_id, RoleService(self.db).token_permissions(session.employee_id)
            ),
            refresh_token=create_refresh_token(
                session.employee_id, session.session_id, session.refresh_jti, session.expires_at
            ),
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            refresh_expires_in=max(int(remaining.total_seconds()), 0),
        )
