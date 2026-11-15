"""Endpoints used by the Users and Role assignment screens."""

from app.services.user.user_service import UserService
from tests.conftest import ADMIN_ID
from tests.test_rbac_api import API, auth, login


def test_list_users_search(client, db, admin_headers):
    service = UserService(db)
    service.create_user("Priya Nair", "E100", "priya-pass-1")
    service.create_user("Rahul Das", "E200", "rahul-pass-1")

    by_name = client.get(f"{API}/users", params={"search": "priya"}, headers=admin_headers).json()
    assert [u["employee_id"] for u in by_name["data"]] == ["E100"]
    assert by_name["total_records"] == 1

    by_id = client.get(f"{API}/users", params={"search": "E2"}, headers=admin_headers).json()
    assert [u["employee_id"] for u in by_id["data"]] == ["E200"]

    page = client.get(f"{API}/users", params={"skip": 0, "limit": 1}, headers=admin_headers).json()
    assert len(page["data"]) == 1 and page["total_records"] == 3  # includes the admin


def test_update_user_name_and_active(client, db, admin_headers):
    UserService(db).create_user("Old Name", "E300", "e300-pass-1")
    user_headers = auth(client, "E300", "e300-pass-1")

    renamed = client.patch(f"{API}/users/E300", json={"name": "  New Name "}, headers=admin_headers)
    assert renamed.status_code == 200
    assert renamed.json()["data"]["name"] == "New Name"
    assert renamed.json()["data"]["modified_by"] == ADMIN_ID

    deactivated = client.patch(f"{API}/users/E300", json={"is_active": False}, headers=admin_headers)
    assert deactivated.json()["data"]["is_active"] is False
    # Deactivating signs the user out and blocks sign-in.
    assert client.get(f"{API}/auth/me", headers=user_headers).status_code == 401
    assert login(client, "E300", "e300-pass-1").status_code == 403

    reactivated = client.patch(f"{API}/users/E300", json={"is_active": True}, headers=admin_headers)
    assert reactivated.json()["data"]["is_active"] is True
    assert login(client, "E300", "e300-pass-1").status_code == 200

    assert client.patch(f"{API}/users/E300", json={}, headers=admin_headers).status_code == 422
    assert client.patch(f"{API}/users/NOPE", json={"name": "X"}, headers=admin_headers).status_code == 404
    own = client.patch(f"{API}/users/{ADMIN_ID}", json={"is_active": False}, headers=admin_headers)
    assert own.status_code == 400


def test_role_members_list_assign_and_remove(client, db, admin_headers):
    UserService(db).create_user("Meera", "E400", "meera-pass-1")
    role_id = client.post(f"{API}/roles", json={"role": "RECRUITER"}, headers=admin_headers).json()["data"]["id"]

    body = {"employee_id": "E400", "role_id": role_id}
    assigned = client.post(f"{API}/role-members", json=body, headers=admin_headers)
    assert assigned.status_code == 201
    member = assigned.json()["data"]
    assert member["user_name"] == "Meera" and member["role_name"] == "RECRUITER"
    assert member["created_by"] == ADMIN_ID
    assert client.post(f"{API}/role-members", json=body, headers=admin_headers).status_code == 409

    everyone = client.get(f"{API}/role-members", headers=admin_headers).json()
    assert {(m["employee_id"], m["role_name"]) for m in everyone["data"]} == {
        (ADMIN_ID, "ADMIN"),
        ("E400", "RECRUITER"),
    }
    one_role = client.get(f"{API}/role-members", params={"role_id": role_id}, headers=admin_headers).json()
    assert [m["employee_id"] for m in one_role["data"]] == ["E400"]

    # Removing hides the assignment; assigning again re-activates it.
    assert client.delete(f"{API}/users/E400/roles/{role_id}", headers=admin_headers).status_code == 200
    assert client.get(f"{API}/role-members", params={"role_id": role_id}, headers=admin_headers).json()["data"] == []
    again = client.post(f"{API}/role-members", json=body, headers=admin_headers)
    assert again.status_code == 201 and again.json()["data"]["id"] == member["id"]

    assert client.post(f"{API}/role-members", json={"employee_id": "NOPE", "role_id": role_id},
                       headers=admin_headers).status_code == 404
    assert client.post(f"{API}/role-members", json={"employee_id": "E400", "role_id": 9999},
                       headers=admin_headers).status_code == 404


def test_list_all_permissions(client, admin_headers):
    all_permissions = client.get(f"{API}/permissions", headers=admin_headers).json()
    assert all_permissions["total_records"] == 111  # seeded ADMIN (93) and HR_RECRUITER (18) permissions

    role_id = client.post(f"{API}/roles", json={"role": "VIEWER"}, headers=admin_headers).json()["data"]["id"]
    action_id = client.get(f"{API}/actions", headers=admin_headers).json()["data"][0]["id"]
    resource_id = client.get(f"{API}/resources", headers=admin_headers).json()["data"][0]["id"]
    client.post(f"{API}/roles/{role_id}/permissions", json={"action_id": action_id, "resource_id": resource_id},
                headers=admin_headers)

    filtered = client.get(f"{API}/permissions", params={"role_id": role_id}, headers=admin_headers).json()
    assert [(p["action_id"], p["resource_id"]) for p in filtered["data"]] == [(action_id, resource_id)]
