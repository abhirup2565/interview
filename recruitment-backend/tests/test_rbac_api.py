from app.core.rbac import ActionCode, ResourceCode
from app.services.role_access.role_service import RoleService
from app.services.user.user_service import UserService
from tests.conftest import ADMIN_ID, run_seed_files

API = "/api/v1"


def login(client, employee_id, password):
    return client.post(f"{API}/auth/signin", json={"employee_id": employee_id, "password": password})


def auth(client, employee_id, password):
    response = login(client, employee_id, password)
    assert response.status_code == 200, response.json()
    return {"Authorization": f"Bearer {response.json()['data']['access_token']}"}


def test_login_rejects_bad_credentials(client, admin_headers):
    response = login(client, ADMIN_ID, "wrong-password")
    assert response.status_code == 401
    assert response.json()["message"] == "Invalid employee ID or password"
    assert login(client, "NOPE", "whatever").status_code == 401


def test_seeded_admin_can_log_in(client):
    run_seed_files("role_access", "user")
    headers = auth(client, "EMP001", "admin@123")
    assert client.get(f"{API}/roles", headers=headers).status_code == 200


def test_protected_routes_need_a_valid_token(client):
    assert client.get(f"{API}/roles").status_code == 401
    bad = client.get(f"{API}/roles", headers={"Authorization": "Bearer not-a-token"})
    assert bad.status_code == 401
    assert bad.json() == {"status_code": 401, "message": "Invalid or expired token", "data": None}


def test_user_without_permission_is_forbidden(client, db, admin_headers):
    UserService(db).create_user("Plain", "E10", "plain-pass-1")
    headers = auth(client, "E10", "plain-pass-1")

    assert client.get(f"{API}/roles", headers=headers).status_code == 403
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 200


def test_granting_a_permission_opens_only_that_route(client, db, admin_headers):
    UserService(db).create_user("Reader", "E11", "reader-pass-1")
    rbac = RoleService(db)
    role = rbac.create_role("ROLE_READER")
    read = rbac.actions.get_by_code(ActionCode.READ)
    roles_resource = rbac.resources.get_by_code(ResourceCode.ROLE)
    rbac.create_permission(role.id, read.id, roles_resource.id)
    rbac.set_user_roles("E11", [role.id])

    headers = auth(client, "E11", "reader-pass-1")
    assert client.get(f"{API}/roles", headers=headers).status_code == 200
    assert client.post(f"{API}/roles", json={"role": "X"}, headers=headers).status_code == 403
    assert client.get(f"{API}/users", headers=headers).status_code == 403


def test_user_endpoints_never_return_password(client, admin_headers):
    created = client.post(
        f"{API}/users",
        json={"name": "Dana", "employee_id": "E20", "password": "dana-pass-1"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    data = created.json()["data"]
    assert "password" not in data
    assert data["created_by"] == ADMIN_ID and data["created_at"]

    listed = client.get(f"{API}/users", headers=admin_headers).json()
    assert listed["total_records"] == 2
    assert all("password" not in user for user in listed["data"])

    name = client.get(f"{API}/users/E20/name", headers=admin_headers).json()
    assert name["data"] == {"employee_id": "E20", "name": "Dana"}


def test_create_user_validation_and_duplicate(client, admin_headers):
    short = client.post(
        f"{API}/users", json={"name": "X", "employee_id": "E21", "password": "short"}, headers=admin_headers
    )
    assert short.status_code == 422
    assert short.json()["data"][0]["field"] == "password"

    body = {"name": "Eve", "employee_id": "E21", "password": "eve-pass-12"}
    assert client.post(f"{API}/users", json=body, headers=admin_headers).status_code == 201
    assert client.post(f"{API}/users", json=body, headers=admin_headers).status_code == 409


def test_revoke_user_locks_them_out(client, db, admin_headers):
    UserService(db).create_user("Finn", "E30", "finn-pass-1")
    headers = auth(client, "E30", "finn-pass-1")

    revoked = client.post(f"{API}/users/E30/revoke", headers=admin_headers)
    assert revoked.status_code == 200
    assert revoked.json()["data"]["is_active"] is False
    assert revoked.json()["data"]["modified_by"] == ADMIN_ID

    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401  # old token
    assert login(client, "E30", "finn-pass-1").status_code == 403

    own = client.post(f"{API}/users/{ADMIN_ID}/revoke", headers=admin_headers)
    assert own.status_code == 400


def test_password_change_endpoints(client, db, admin_headers):
    UserService(db).create_user("Gina", "E40", "gina-pass-1")
    assert client.put(
        f"{API}/users/E40/password", json={"new_password": "gina-pass-2"}, headers=admin_headers
    ).status_code == 200
    headers = auth(client, "E40", "gina-pass-2")

    wrong = client.put(
        f"{API}/auth/me/password",
        json={"current_password": "nope-nope", "new_password": "gina-pass-3"},
        headers=headers,
    )
    assert wrong.status_code == 400
    ok = client.put(
        f"{API}/auth/me/password",
        json={"current_password": "gina-pass-2", "new_password": "gina-pass-3"},
        headers=headers,
    )
    assert ok.status_code == 200
    assert login(client, "E40", "gina-pass-3").status_code == 200


def test_role_permission_and_user_role_flow(client, db, admin_headers):
    UserService(db).create_user("Hank", "E50", "hank-pass-1")

    role = client.post(f"{API}/roles", json={"role": "INTERVIEWER"}, headers=admin_headers)
    assert role.status_code == 201
    role_id = role.json()["data"]["id"]
    assert role.json()["data"]["created_by"] == ADMIN_ID
    assert client.post(f"{API}/roles", json={"role": "INTERVIEWER"}, headers=admin_headers).status_code == 409

    renamed = client.patch(f"{API}/roles/{role_id}", json={"role": "PANELIST"}, headers=admin_headers)
    assert renamed.json()["data"]["modified_by"] == ADMIN_ID

    action = client.post(f"{API}/actions", json={"action_code": " approve "}, headers=admin_headers)
    assert action.status_code == 201 and action.json()["data"]["action_code"] == "APPROVE"
    action_id = action.json()["data"]["id"]
    resource = client.post(
        f"{API}/resources", json={"resource_code": "OFFER", "resource_description": "Offers"}, headers=admin_headers
    )
    resource_id = resource.json()["data"]["id"]

    perm_body = {"action_id": action_id, "resource_id": resource_id}
    permission = client.post(f"{API}/roles/{role_id}/permissions", json=perm_body, headers=admin_headers)
    assert permission.status_code == 201
    dup = client.post(f"{API}/roles/{role_id}/permissions", json=perm_body, headers=admin_headers)
    assert dup.status_code == 409
    missing = client.post(
        f"{API}/roles/{role_id}/permissions", json={"action_id": 9999, "resource_id": resource_id},
        headers=admin_headers,
    )
    assert missing.status_code == 404

    roles = client.put(f"{API}/users/E50/roles", json={"role_ids": [role_id]}, headers=admin_headers)
    assert roles.status_code == 200
    assert roles.json()["total_records"] == 1
    assigned = roles.json()["data"][0]
    assert assigned["role"]["role"] == "PANELIST" and assigned["created_by"] == ADMIN_ID

    check_body = {"employee_id": "E50", "action_id": action_id, "resource_id": resource_id}
    check = client.post(f"{API}/permissions/check", json=check_body, headers=admin_headers)
    assert check.json()["data"]["authorised"] is True

    assert client.delete(f"{API}/users/E50/roles/{role_id}", headers=admin_headers).status_code == 200
    check = client.post(f"{API}/permissions/check", json=check_body, headers=admin_headers)
    assert check.json()["data"]["authorised"] is False

    bad_roles = client.put(f"{API}/users/E50/roles", json={"role_ids": [9999]}, headers=admin_headers)
    assert bad_roles.status_code == 404

    assert client.delete(f"{API}/roles/{role_id}", headers=admin_headers).status_code == 200
    assert client.get(f"{API}/roles/{role_id}", headers=admin_headers).status_code == 404


def test_action_and_resource_endpoints(client, admin_headers):
    actions = client.get(f"{API}/actions", headers=admin_headers).json()
    assert {a["action_code"] for a in actions["data"]} == {"CREATE", "READ", "UPDATE", "DELETE", "PUBLISH"}
    first = actions["data"][0]
    single = client.get(f"{API}/actions/{first['id']}", headers=admin_headers).json()["data"]
    assert single == first

    bad_code = client.post(f"{API}/actions", json={"action_code": "has space"}, headers=admin_headers)
    assert bad_code.status_code == 422

    resource = client.post(f"{API}/resources", json={"resource_code": "INTERVIEW"}, headers=admin_headers).json()["data"]
    patched = client.patch(
        f"{API}/resources/{resource['id']}", json={"resource_description": "Interviews"}, headers=admin_headers
    )
    assert patched.json()["data"]["resource_description"] == "Interviews"
    empty_patch = client.patch(f"{API}/resources/{resource['id']}", json={}, headers=admin_headers)
    assert empty_patch.status_code == 422
    assert client.delete(f"{API}/resources/{resource['id']}", headers=admin_headers).status_code == 200
    assert client.get(f"{API}/resources/{resource['id']}", headers=admin_headers).status_code == 404


def test_candidate_routes_need_token_and_record_audit_user(client, admin_headers):
    body = {"full_name": "Ivy", "email": "ivy@example.com"}
    assert client.post(f"{API}/candidates", json=body).status_code == 401

    response = client.post(f"{API}/candidates", json=body, headers=admin_headers)
    assert response.status_code == 201
    created = response.json()["data"]
    assert created["created_by"] == ADMIN_ID and created["created_at"]
    assert created["modified_by"] is None and created["modified_at"] is None

    patched = client.patch(
        f"{API}/candidates/{created['id']}", json={"phone": "123"}, headers=admin_headers
    ).json()["data"]
    assert patched["modified_by"] == ADMIN_ID and patched["modified_at"] is not None
    assert client.get(f"{API}/candidates", headers=admin_headers).json()["total_records"] == 1
