from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import ConflictException, NotFoundException
from app.models.role_access.resource import Resource

UNSET: Any = object()


class ResourceService:
    def __init__(self, db: Session, actor_id: str | None = None):
        self.db = db
        self.actor_id = actor_id  # employee_id written to the audit columns

    def list_all(self) -> list[Resource]:
        return list(self.db.scalars(select(Resource).order_by(Resource.id)))

    def get_resource(self, resource_id: int) -> Resource:
        resource = self.db.get(Resource, resource_id)
        if resource is None:
            raise NotFoundException(f"Resource {resource_id} not found")
        return resource

    def get_by_code(self, resource_code: str) -> Resource | None:
        return self.db.scalar(select(Resource).where(Resource.resource_code == resource_code))

    def create_resource(self, resource_code: str, resource_description: str | None = None) -> Resource:
        self._ensure_code_free(resource_code)
        resource = Resource(resource_code=resource_code, resource_description=resource_description)
        resource.set_audit_mixin_on_create(self.actor_id)
        with transaction(self.db):
            self.db.add(resource)
        return resource

    def update_resource(
        self,
        resource_id: int,
        resource_code: str | None = None,
        resource_description: str | None = UNSET,
    ) -> Resource:
        """Update the code and/or description. Pass resource_description=None to clear it."""
        resource = self.get_resource(resource_id)
        if resource_code is not None and resource_code != resource.resource_code:
            self._ensure_code_free(resource_code, exclude_id=resource_id)
        with transaction(self.db):
            if resource_code is not None:
                resource.resource_code = resource_code
            if resource_description is not UNSET:
                resource.resource_description = resource_description
            resource.set_audit_mixin_on_update(self.actor_id)
        return resource

    def delete_resource(self, resource_id: int) -> None:
        """Delete the resource; permissions that use it are removed by the DB cascade."""
        resource = self.get_resource(resource_id)
        with transaction(self.db):
            self.db.delete(resource)

    def _ensure_code_free(self, resource_code: str, exclude_id: int | None = None) -> None:
        query = select(Resource.id).where(Resource.resource_code == resource_code)
        if exclude_id is not None:
            query = query.where(Resource.id != exclude_id)
        if self.db.scalar(query) is not None:
            raise ConflictException(f"Resource {resource_code} already exists")
