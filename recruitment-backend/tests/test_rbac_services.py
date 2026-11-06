import pytest
from sqlalchemy import func, select

from app.core.context import request_context
from app.core.exceptions import ConflictException, NotFoundException
from app.models.role_access import RolePermission, UserRoleMapping
from app.services.role_access.role_service import RoleService
from app.services.user.user_service import UserService
from tests.conftest import run_seed_files

ACTOR = "TESTER"


@pytest.fixture(autouse=True)
def signed_in_actor():
    """Act as ACTOR, like the auth middleware does for a real request."""
    with request_context(ACTOR, "test-session"):
        yield


@pytest.fixture
def users(db):
    return UserService(db)


@pytest.fixture
def rbac(db):
    return RoleService(db)


@pytest.fixture
def setup(users, rbac):
    """A user, a role, an action and a resource."""
    user = users.create_user("Alice", "E1", "password-1")
    role = rbac.create_role("RECRUITER")
    action = rbac.create_action("READ")
    resource = rbac.create_resource("INTERVIEW_SLOT", "Interview slots")
    return user, role, action, resource


# ---------- Audit ----------

def test_audit_fields_on_create_and_update(rbac):
    role = rbac.create_role("HR")
    assert role.created_by == ACTOR and role.created_at is not None
    assert role.modified_by is None and role.modified_at is None

    with request_context("EDITOR"):
        updated = rbac.update_role(role.id, "HR_MANAGER")
    assert updated.created_by == ACTOR
    assert updated.modified_by == "EDITOR" and updated.modified_at >= updated.created_at


def test_audit_on_user_role_changes(rbac, setup):
    _, role, _, _ = setup
    [mapping] = rbac.set_user_roles("E1", [role.id])
    assert mapping.created_by == ACTOR and mapping.modified_by is None
    rbac.revoke_user_role("E1", role.id)
    assert mapping.modified_by == ACTOR and mapping.modified_at is not None


# ---------- Users ----------

def test_duplicate_employee_id_rejected(users):
    users.create_user("Bob", "E2", "secret-pass")
    with pytest.raises(ConflictException):
        users.create_user("Bobby", "E2", "secret-pass")


def test_get_name_change_password_and_revoke(users):
    users.create_user("Carol", "E3", "first-pass")
    assert users.get_name("E3") == "Carol"

    users.change_password("E3", "second-pass")
    assert users.authenticate("E3", "second-pass") is not None
    assert users.authenticate("E3", "first-pass") is None

    revoked = users.revoke_user("E3")
    assert revoked.is_active is False and revoked.modified_by == ACTOR
    assert users.revoke_user("E3").is_active is False  # idempotent


def test_user_operations_on_missing_user(users):
    for call in (
        lambda: users.get_name("NOPE"),
        lambda: users.revoke_user("NOPE"),
        lambda: users.change_password("NOPE", "whatever-1"),
    ):
        with pytest.raises(NotFoundException):
            call()
    assert users.authenticate("NOPE", "whatever-1") is None


# ---------- Roles, actions, resources ----------

def test_role_crud(rbac):
    role = rbac.create_role("HR")
    with pytest.raises(ConflictException):
        rbac.create_role("HR")
    assert rbac.update_role(role.id, "HR_MANAGER").role == "HR_MANAGER"
    rbac.delete_role(role.id)
    with pytest.raises(NotFoundException):
        rbac.get_role(role.id)


def test_action_crud(rbac):
    action = rbac.create_action("APPROVE")
    assert [a.action_code for a in rbac.actions.list_all()] == ["APPROVE"]
    assert rbac.actions.get_action_code(action.id) == "APPROVE"
    with pytest.raises(ConflictException):
        rbac.create_action("APPROVE")
    assert rbac.update_action(action.id, "REJECT").action_code == "REJECT"
    rbac.delete_action(action.id)
    with pytest.raises(NotFoundException):
        rbac.actions.get_action_code(action.id)


def test_resource_crud(rbac):
    resource = rbac.create_resource("JOB", "Job openings")
    assert rbac.resources.get_resource(resource.id).resource_description == "Job openings"
    assert len(rbac.resources.list_all()) == 1
    with pytest.raises(ConflictException):
        rbac.create_resource("JOB")
    updated = rbac.update_resource(resource.id, resource_description=None)
    assert updated.resource_code == "JOB" and updated.resource_description is None
    rbac.delete_resource(resource.id)
    with pytest.raises(NotFoundException):
        rbac.resources.get_resource(resource.id)


# ---------- Permissions ----------

def test_permission_create_duplicate_and_invalid_refs(rbac, setup):
    _, role, action, resource = setup
    permission = rbac.create_permission(role.id, action.id, resource.id)
    assert permission.id and permission.created_by == ACTOR

    with pytest.raises(ConflictException):
        rbac.create_permission(role.id, action.id, resource.id)
    with pytest.raises(NotFoundException):
        rbac.create_permission(9999, action.id, resource.id)
    with pytest.raises(NotFoundException):
        rbac.create_permission(role.id, 9999, resource.id)
    with pytest.raises(NotFoundException):
        rbac.create_permission(role.id, action.id, 9999)


def test_permission_update_and_delete(rbac, setup):
    _, role, action, resource = setup
    write = rbac.create_action("WRITE")
    p1 = rbac.create_permission(role.id, action.id, resource.id)
    p2 = rbac.create_permission(role.id, write.id, resource.id)

    with pytest.raises(ConflictException):  # would duplicate p1
        rbac.update_permission(p2.id, action_id=action.id)
    with pytest.raises(NotFoundException):
        rbac.update_permission(p2.id, resource_id=9999)

    other = rbac.create_resource("JOB")
    assert rbac.update_permission(p2.id, resource_id=other.id).resource_id == other.id

    rbac.delete_permission(p1.id)
    with pytest.raises(NotFoundException):
        rbac.delete_permission(p1.id)


# ---------- User roles ----------

def test_set_get_and_revoke_user_roles(rbac, setup):
    _, role, _, _ = setup
    other = rbac.create_role("INTERVIEWER")

    result = rbac.set_user_roles("E1", [role.id, other.id, role.id])  # duplicate ignored
    assert sorted(m.role_id for m in result) == sorted([role.id, other.id])

    # Setting again replaces the set: `other` is deactivated, not duplicated.
    assert [m.role_id for m in rbac.set_user_roles("E1", [role.id])] == [role.id]

    rbac.revoke_user_role("E1", role.id)
    assert rbac.get_user_roles("E1") == []
    with pytest.raises(NotFoundException):
        rbac.revoke_user_role("E1", role.id)

    # Re-assigning re-activates the existing row instead of adding a new one.
    rbac.set_user_roles("E1", [role.id])
    count = rbac.db.scalar(select(func.count()).select_from(UserRoleMapping))
    assert count == 2


def test_set_user_roles_is_all_or_nothing(rbac, setup):
    _, role, _, _ = setup
    rbac.set_user_roles("E1", [role.id])
    with pytest.raises(NotFoundException):
        rbac.set_user_roles("E1", [9999])
    assert [m.role_id for m in rbac.get_user_roles("E1")] == [role.id]


def test_set_user_roles_unknown_user(rbac, setup):
    _, role, _, _ = setup
    with pytest.raises(NotFoundException):
        rbac.set_user_roles("NOPE", [role.id])


def test_delete_role_removes_permissions_and_assignments(rbac, setup):
    _, role, action, resource = setup
    rbac.create_permission(role.id, action.id, resource.id)
    rbac.set_user_roles("E1", [role.id])
    rbac.delete_role(role.id)
    assert rbac.db.scalar(select(func.count()).select_from(RolePermission)) == 0
    assert rbac.db.scalar(select(func.count()).select_from(UserRoleMapping)) == 0


# ---------- Seed SQL ----------

def test_seed_sql_files_are_idempotent(rbac):
    run_seed_files("role_access", "user")
    run_seed_files("role_access", "user")

    assert len(rbac.actions.list_all()) == 5
    assert len(rbac.resources.list_all()) == 21
    admin = rbac.get_role_by_name("ADMIN")
    assert admin.created_by == "SYSTEM" and admin.created_at is not None
    assert len(rbac.list_permissions(admin.id)) == 85
    assert [m.role_id for m in rbac.get_user_roles("EMP001")] == [admin.id]


# ---------- is_user_authorised ----------

def test_is_user_authorised(rbac, users, setup):
    _, role, action, resource = setup
    write = rbac.create_action("WRITE")

    assert not rbac.is_user_authorised("E1", action.id, resource.id)  # no roles yet

    rbac.create_permission(role.id, action.id, resource.id)
    rbac.set_user_roles("E1", [role.id])
    assert rbac.is_user_authorised("E1", action.id, resource.id)
    assert not rbac.is_user_authorised("E1", write.id, resource.id)  # no matching permission
    assert not rbac.is_user_authorised("NOPE", action.id, resource.id)  # unknown user

    rbac.revoke_user_role("E1", role.id)
    assert not rbac.is_user_authorised("E1", action.id, resource.id)  # inactive assignment

    rbac.set_user_roles("E1", [role.id])
    users.revoke_user("E1")
    assert not rbac.is_user_authorised("E1", action.id, resource.id)  # inactive user
