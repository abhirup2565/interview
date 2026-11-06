from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import ConflictException, NotFoundException
from app.core.rbac import TOKEN_RESOURCES
from app.models.role_access.action import Action
from app.models.role_access.resource import Resource
from app.models.role_access.role import Role
from app.models.role_access.role_permission import RolePermission
from app.models.role_access.user_role_mapping import UserRoleMapping
from app.services.role_access.action_service import ActionService
from app.services.role_access.resource_service import UNSET, ResourceService
from app.models.user.user import User


class RoleService:
    """Roles, permissions, user-role assignments and authorization checks."""

    def __init__(self, db: Session):
        self.db = db
        self.actions = ActionService(db)
        self.resources = ResourceService(db)

    # ---------- Roles ----------

    def list_roles(self) -> list[Role]:
        return list(self.db.scalars(select(Role).order_by(Role.id)))

    def get_role(self, role_id: int) -> Role:
        role = self.db.get(Role, role_id)
        if role is None:
            raise NotFoundException(f"Role {role_id} not found")
        return role

    def get_role_by_name(self, role_name: str) -> Role | None:
        return self.db.scalar(select(Role).where(Role.role == role_name))

    def create_role(self, role_name: str) -> Role:
        self._ensure_role_name_free(role_name)
        role = Role(role=role_name)
        role.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(role)
        return role

    def update_role(self, role_id: int, role_name: str) -> Role:
        role = self.get_role(role_id)
        if role_name != role.role:
            self._ensure_role_name_free(role_name, exclude_id=role_id)
        with transaction(self.db):
            role.role = role_name
            role.set_audit_mixin_on_update()
        return role

    def delete_role(self, role_id: int) -> None:
        """Delete the role; its permissions and user assignments go with it (DB cascade)."""
        role = self.get_role(role_id)
        with transaction(self.db):
            self.db.delete(role)

    # ---------- Actions / resources (delegated) ----------

    def create_action(self, action_code: str) -> Action:
        return self.actions.create_action(action_code)

    def update_action(self, action_id: int, action_code: str) -> Action:
        return self.actions.update_action(action_id, action_code)

    def delete_action(self, action_id: int) -> None:
        self.actions.delete_action(action_id)

    def create_resource(self, resource_code: str, resource_description: str | None = None) -> Resource:
        return self.resources.create_resource(resource_code, resource_description)

    def update_resource(
        self,
        resource_id: int,
        resource_code: str | None = None,
        resource_description: str | None = UNSET,
    ) -> Resource:
        return self.resources.update_resource(resource_id, resource_code, resource_description)

    def delete_resource(self, resource_id: int) -> None:
        self.resources.delete_resource(resource_id)

    # ---------- Permissions ----------

    def list_all_permissions(self, role_id: int | None = None) -> list[RolePermission]:
        """Every permission, or only those of `role_id`."""
        query = select(RolePermission).order_by(RolePermission.role_id, RolePermission.id)
        if role_id is not None:
            query = query.where(RolePermission.role_id == role_id)
        return list(self.db.scalars(query))

    def list_permissions(self, role_id: int) -> list[RolePermission]:
        self.get_role(role_id)
        return list(
            self.db.scalars(
                select(RolePermission).where(RolePermission.role_id == role_id).order_by(RolePermission.id)
            )
        )

    def get_permission(self, permission_id: int) -> RolePermission:
        permission = self.db.get(RolePermission, permission_id)
        if permission is None:
            raise NotFoundException(f"Permission {permission_id} not found")
        return permission

    def create_permission(self, role_id: int, action_id: int, resource_id: int) -> RolePermission:
        self._validate_permission_refs(role_id, action_id, resource_id)
        self._ensure_permission_free(role_id, action_id, resource_id)
        permission = RolePermission(role_id=role_id, action_id=action_id, resource_id=resource_id)
        permission.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(permission)
        return permission

    def update_permission(
        self,
        permission_id: int,
        role_id: int | None = None,
        action_id: int | None = None,
        resource_id: int | None = None,
    ) -> RolePermission:
        permission = self.get_permission(permission_id)
        new_role = role_id if role_id is not None else permission.role_id
        new_action = action_id if action_id is not None else permission.action_id
        new_resource = resource_id if resource_id is not None else permission.resource_id

        self._validate_permission_refs(new_role, new_action, new_resource)
        self._ensure_permission_free(new_role, new_action, new_resource, exclude_id=permission_id)
        with transaction(self.db):
            permission.role_id = new_role
            permission.action_id = new_action
            permission.resource_id = new_resource
            permission.set_audit_mixin_on_update()
        return permission

    def delete_permission(self, permission_id: int) -> None:
        permission = self.get_permission(permission_id)
        with transaction(self.db):
            self.db.delete(permission)

    # ---------- User roles ----------

    def get_user_roles(self, employee_id: str) -> list[UserRoleMapping]:
        """Active role assignments of the user."""
        self._get_user(employee_id)
        return list(
            self.db.scalars(
                select(UserRoleMapping)
                .where(UserRoleMapping.employee_id == employee_id, UserRoleMapping.is_active.is_(True))
                .order_by(UserRoleMapping.role_id)
            )
        )

    def set_user_roles(self, employee_id: str, role_ids: Iterable[int]) -> list[UserRoleMapping]:
        """Make `role_ids` the user's exact set of active roles.

        Listed roles are assigned (or re-activated); any other active role is
        deactivated. All changes happen in one transaction.
        """
        wanted = list(dict.fromkeys(role_ids))  # de-duplicate, keep order
        # Lock the user row so concurrent updates for the same user run one at a time.
        self._get_user(employee_id, for_update=True)
        self._ensure_roles_exist(wanted)

        existing = {
            mapping.role_id: mapping
            for mapping in self.db.scalars(
                select(UserRoleMapping).where(UserRoleMapping.employee_id == employee_id)
            )
        }
        with transaction(self.db):
            for role_id, mapping in existing.items():
                should_be_active = role_id in wanted
                if mapping.is_active != should_be_active:
                    mapping.is_active = should_be_active
                    mapping.set_audit_mixin_on_update()
            for role_id in wanted:
                if role_id not in existing:
                    mapping = UserRoleMapping(employee_id=employee_id, role_id=role_id, is_active=True)
                    mapping.set_audit_mixin_on_create()
                    self.db.add(mapping)
        return self.get_user_roles(employee_id)

    def list_role_members(self, role_id: int | None = None) -> list[tuple[UserRoleMapping, str]]:
        """Active assignments with the user's name, optionally for one role."""
        query = (
            select(UserRoleMapping, User.name)
            .join(User, User.employee_id == UserRoleMapping.employee_id)
            .where(UserRoleMapping.is_active.is_(True))
            .order_by(UserRoleMapping.role_id, UserRoleMapping.employee_id)
        )
        if role_id is not None:
            query = query.where(UserRoleMapping.role_id == role_id)
        return [(mapping, name) for mapping, name in self.db.execute(query)]

    def assign_role(self, employee_id: str, role_id: int) -> tuple[UserRoleMapping, str]:
        """Give the user one more role (re-activating an old assignment if there is one)."""
        user = self._get_user(employee_id, for_update=True)
        self.get_role(role_id)
        mapping = self.db.scalar(
            select(UserRoleMapping).where(
                UserRoleMapping.employee_id == employee_id, UserRoleMapping.role_id == role_id
            )
        )
        if mapping is not None and mapping.is_active:
            raise ConflictException(f"User {employee_id} already has this role")
        with transaction(self.db):
            if mapping is None:
                mapping = UserRoleMapping(employee_id=employee_id, role_id=role_id, is_active=True)
                mapping.set_audit_mixin_on_create()
                self.db.add(mapping)
            else:
                mapping.is_active = True
                mapping.set_audit_mixin_on_update()
        self.db.refresh(mapping)
        return mapping, user.name

    def revoke_user_role(self, employee_id: str, role_id: int) -> None:
        self._get_user(employee_id)
        mapping = self.db.scalar(
            select(UserRoleMapping).where(
                UserRoleMapping.employee_id == employee_id,
                UserRoleMapping.role_id == role_id,
                UserRoleMapping.is_active.is_(True),
            )
        )
        if mapping is None:
            raise NotFoundException(f"User {employee_id} has no active assignment for role {role_id}")
        with transaction(self.db):
            mapping.is_active = False
            mapping.set_audit_mixin_on_update()

    # ---------- Authorization ----------

    def token_permissions(self, emp_id: str) -> list[str]:
        """The user's permissions on other services' resources, as "RESOURCE:ACTION" strings."""
        rows = self.db.execute(
            select(Resource.resource_code, Action.action_code)
            .select_from(UserRoleMapping)
            .join(RolePermission, RolePermission.role_id == UserRoleMapping.role_id)
            .join(Resource, Resource.id == RolePermission.resource_id)
            .join(Action, Action.id == RolePermission.action_id)
            .where(
                UserRoleMapping.employee_id == emp_id,
                UserRoleMapping.is_active.is_(True),
                Resource.resource_code.in_(TOKEN_RESOURCES),
            )
            .distinct()
        ).all()
        return sorted(f"{resource}:{action}" for resource, action in rows)

    def is_user_authorised(self, emp_id: str, action_id: int, resource_id: int) -> bool:
        user = self.db.scalar(select(User).where(User.employee_id == emp_id))
        if user is None or not user.is_active:
            return False

        role_ids = list(
            self.db.scalars(
                select(UserRoleMapping.role_id).where(
                    UserRoleMapping.employee_id == emp_id, UserRoleMapping.is_active.is_(True)
                )
            )
        )
        if not role_ids:
            return False

        match = self.db.scalar(
            select(RolePermission.id)
            .where(
                RolePermission.role_id.in_(role_ids),
                RolePermission.action_id == action_id,
                RolePermission.resource_id == resource_id,
            )
            .limit(1)
        )
        return match is not None

    # ---------- Helpers ----------

    def _get_user(self, employee_id: str, for_update: bool = False) -> User:
        query = select(User).where(User.employee_id == employee_id)
        if for_update:
            query = query.with_for_update()
        user = self.db.scalar(query)
        if user is None:
            raise NotFoundException(f"User {employee_id} not found")
        return user

    def _ensure_roles_exist(self, role_ids: list[int]) -> None:
        if not role_ids:
            return
        found = set(self.db.scalars(select(Role.id).where(Role.id.in_(role_ids))))
        missing = [role_id for role_id in role_ids if role_id not in found]
        if missing:
            raise NotFoundException(f"Roles not found: {missing}")

    def _ensure_role_name_free(self, role_name: str, exclude_id: int | None = None) -> None:
        query = select(Role.id).where(Role.role == role_name)
        if exclude_id is not None:
            query = query.where(Role.id != exclude_id)
        if self.db.scalar(query) is not None:
            raise ConflictException(f"Role {role_name} already exists")

    def _validate_permission_refs(self, role_id: int, action_id: int, resource_id: int) -> None:
        self.get_role(role_id)
        self.actions.get_action(action_id)
        self.resources.get_resource(resource_id)

    def _ensure_permission_free(
        self, role_id: int, action_id: int, resource_id: int, exclude_id: int | None = None
    ) -> None:
        query = select(RolePermission.id).where(
            RolePermission.role_id == role_id,
            RolePermission.action_id == action_id,
            RolePermission.resource_id == resource_id,
        )
        if exclude_id is not None:
            query = query.where(RolePermission.id != exclude_id)
        if self.db.scalar(query) is not None:
            raise ConflictException("This role already has a permission for that action and resource")
