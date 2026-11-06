"""Route dependencies: permission checks against the permissions in the access token."""

from fastapi import Depends, Request

from app.core.exceptions import ForbiddenException


def require_permission(resource: str, action: str):
    """E.g. require_permission("INBOUND_EMAIL", "READ"). The permission is granted on
    Recruitment's role screens and carried in the token as "INBOUND_EMAIL:READ"."""
    needed = f"{resource}:{action}"

    def check(request: Request) -> None:
        if needed not in getattr(request.state, "permissions", frozenset()):
            raise ForbiddenException(f"You don't have permission to {action.lower()} {resource.lower().replace('_', ' ')}s")

    return Depends(check)
