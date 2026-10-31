# Import every model here so Base.metadata knows about all tables.
from app.models.auth import UserSession
from app.models.authorisation import (
    AuthorisationRequest,
    AuthorisationRequestStep,
    AuthorisationTemplate,
    AuthorisationTemplateStep,
    Authoriser,
    AuthoriserGroup,
    AuthoriserGroupMember,
)
from app.models.candidate import Candidate
from app.models.events import OutboxEvent
from app.models.role_access import Action, Resource, Role, RolePermission, UserRoleMapping
from app.models.user import User

__all__ = [
    "Action",
    "AuthorisationRequest",
    "AuthorisationRequestStep",
    "AuthorisationTemplate",
    "AuthorisationTemplateStep",
    "Authoriser",
    "AuthoriserGroup",
    "AuthoriserGroupMember",
    "Candidate",
    "OutboxEvent",
    "Resource",
    "Role",
    "RolePermission",
    "User",
    "UserRoleMapping",
    "UserSession",
]
