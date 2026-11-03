"""Authorisation HTTP API: permissions, configuration and the approval flow."""

import pytest
from sqlalchemy import func, select

from app.core.context import request_context
from app.models.events import OutboxEvent
from app.services.user.user_service import UserService
from tests.conftest import ADMIN_ID, run_seed_files
from tests.test_rbac_api import API, auth

PASSWORD = "password-123"


@pytest.fixture
def make_user(db):
    def create(employee_id, name=None):
        with request_context("SYSTEM"):
            UserService(db).create_user(name or f"User {employee_id}", employee_id, PASSWORD)
        return employee_id

    return create


def headers_for(client, employee_id):
    return auth(client, employee_id, PASSWORD)


def ok(response, code=200):
    assert response.status_code == code, response.json()
    return response.json()["data"]


@pytest.fixture
def job_setup(client, admin_headers, make_user):
    """Seeded JOB_PUBLISH with one member per group, all created through the API."""
    run_seed_files("authorisation")
    groups = {g["code"]: g for g in ok(client.get(f"{API}/authoriser-groups", headers=admin_headers))}
    people = {}
    for employee_id, group_code in (("HR1", "HR_MANAGERS"), ("FIN1", "FINANCE_MANAGERS"), ("PMO1", "PMO")):
        make_user(employee_id, f"Name {employee_id}")
        authoriser = ok(
            client.post(f"{API}/authorisers", json={"employee_id": employee_id, "department": group_code}, headers=admin_headers),
            201,
        )
        ok(client.post(f"{API}/authoriser-groups/{groups[group_code]['id']}/members",
                       json={"authoriser_id": authoriser["id"]}, headers=admin_headers))
        people[employee_id] = headers_for(client, employee_id)
    return people


# ---------- Access ----------

def test_routes_need_a_token_and_permissions(client, admin_headers, make_user):
    for path in ("/authorisers", "/authoriser-groups", "/authorisation-templates", "/authorisation-requests/inbox"):
        assert client.get(f"{API}{path}").status_code == 401

    make_user("PLAIN")
    plain = headers_for(client, "PLAIN")
    for path in ("/authorisers", "/authoriser-groups", "/authorisation-templates", "/authorisation-requests"):
        assert client.get(f"{API}{path}", headers=plain).status_code == 403
    start = {"template_code": "JOB_PUBLISH", "entity_type": "JOB", "entity_id": "1"}
    assert client.post(f"{API}/authorisation-requests", json=start, headers=plain).status_code == 403
    # Everyone may look at their own inbox and requests.
    assert ok(client.get(f"{API}/authorisation-requests/inbox", headers=plain)) == []
    assert ok(client.get(f"{API}/authorisation-requests/mine", headers=plain)) == []


# ---------- Configuration ----------

def test_authorisers_and_groups(client, admin_headers, make_user):
    make_user("E1", "Asha")
    created = ok(client.post(f"{API}/authorisers", json={"employee_id": "E1", "department": " HR "}, headers=admin_headers), 201)
    assert (created["name"], created["department"], created["is_active"], created["created_by"]) == ("Asha", "HR", True, ADMIN_ID)
    assert client.post(f"{API}/authorisers", json={"employee_id": "E1", "department": "HR"}, headers=admin_headers).status_code == 409
    assert client.post(f"{API}/authorisers", json={"employee_id": "NOPE", "department": "HR"}, headers=admin_headers).status_code == 404
    assert client.patch(f"{API}/authorisers/{created['id']}", json={}, headers=admin_headers).status_code == 422

    group = ok(client.post(f"{API}/authoriser-groups", json={"code": " leads ", "description": "Leads"}, headers=admin_headers), 201)
    assert group["code"] == "LEADS" and group["members"] == []
    assert client.post(f"{API}/authoriser-groups", json={"code": "bad code"}, headers=admin_headers).status_code == 422

    group = ok(client.post(f"{API}/authoriser-groups/{group['id']}/members", json={"authoriser_id": created["id"]}, headers=admin_headers))
    assert [(m["name"], m["is_active"]) for m in group["members"]] == [("Asha", True)] and group["active_member_count"] == 1

    ok(client.patch(f"{API}/authorisers/{created['id']}", json={"is_active": False}, headers=admin_headers))
    group = ok(client.get(f"{API}/authoriser-groups/{group['id']}", headers=admin_headers))
    assert group["members"][0]["is_active"] is False and group["active_member_count"] == 0
    assert ok(client.get(f"{API}/authorisers", params={"active_only": True}, headers=admin_headers)) == []

    group = ok(client.delete(f"{API}/authoriser-groups/{group['id']}/members/{created['id']}", headers=admin_headers))
    assert group["members"] == []
    ok(client.delete(f"{API}/authorisers/{created['id']}", headers=admin_headers))


def test_template_steps_over_http(client, admin_headers, make_user):
    a = ok(client.post(f"{API}/authoriser-groups", json={"code": "A"}, headers=admin_headers), 201)
    b = ok(client.post(f"{API}/authoriser-groups", json={"code": "B"}, headers=admin_headers), 201)
    make_user("SOLO", "Solo")
    solo = ok(client.post(f"{API}/authorisers", json={"employee_id": "SOLO", "department": "PMO"}, headers=admin_headers), 201)

    template = ok(client.post(f"{API}/authorisation-templates", json={"code": "offer"}, headers=admin_headers), 201)
    base = f"{API}/authorisation-templates/{template['id']}/steps"
    ok(client.post(base, json={"is_group": True, "authoriser_group_id": a["id"]}, headers=admin_headers), 201)
    ok(client.post(base, json={"is_group": True, "authoriser_group_id": b["id"]}, headers=admin_headers), 201)
    template = ok(client.post(base, json={"is_group": False, "authoriser_id": solo["id"], "position": 1}, headers=admin_headers), 201)
    assert [(s["step_no"], s["approver_label"]) for s in template["steps"]] == [(1, "Solo (SOLO)"), (2, "A"), (3, "B")]

    ids = [s["id"] for s in template["steps"]]
    template = ok(client.put(f"{base}/order", json={"step_ids": [ids[2], ids[0], ids[1]]}, headers=admin_headers))
    assert [s["approver_label"] for s in template["steps"]] == ["B", "Solo (SOLO)", "A"]

    template = ok(client.patch(f"{base}/{ids[0]}", json={"is_group": True, "authoriser_group_id": a["id"]}, headers=admin_headers))
    assert [s["approver_label"] for s in template["steps"]] == ["B", "A", "A"]
    template = ok(client.delete(f"{base}/{ids[1]}", headers=admin_headers))
    assert [(s["step_no"], s["approver_label"]) for s in template["steps"]] == [(1, "B"), (2, "A")]

    # Validation and ownership
    bad = client.post(base, json={"is_group": True, "authoriser_id": solo["id"]}, headers=admin_headers)
    assert bad.status_code == 422
    other = ok(client.post(f"{API}/authorisation-templates", json={"code": "OTHER"}, headers=admin_headers), 201)
    wrong = client.delete(f"{API}/authorisation-templates/{other['id']}/steps/{ids[2]}", headers=admin_headers)
    assert wrong.status_code == 404
    assert client.put(f"{base}/order", json={"step_ids": [ids[2]]}, headers=admin_headers).status_code == 400

    blocked = client.delete(f"{API}/authoriser-groups/{a['id']}", headers=admin_headers)
    assert blocked.status_code == 409 and "template OFFER step 2" in blocked.json()["message"]


# ---------- Approval flow ----------

def test_full_job_publish_flow(client, db, admin_headers, job_setup):
    hr, fin, pmo = job_setup["HR1"], job_setup["FIN1"], job_setup["PMO1"]
    start = {"template_code": "job_publish", "entity_type": "job", "entity_id": "42"}
    request = ok(client.post(f"{API}/authorisation-requests", json=start, headers=admin_headers), 201)
    assert (request["template_code"], request["entity_type"], request["status"]) == ("JOB_PUBLISH", "JOB", "PENDING")
    assert request["requested_by"] == ADMIN_ID and request["requested_by_name"] == "Admin"
    assert request["can_decide"] is False  # the admin isn't an approver
    assert client.post(f"{API}/authorisation-requests", json=start, headers=admin_headers).status_code == 409

    inbox = ok(client.get(f"{API}/authorisation-requests/inbox", headers=hr))
    assert [(r["id"], r["can_decide"]) for r in inbox] == [(request["id"], True)]
    assert ok(client.get(f"{API}/authorisation-requests/inbox", headers=fin)) == []

    rid = request["id"]
    assert client.post(f"{API}/authorisation-requests/{rid}/approve", json={"step_no": 1}, headers=fin).status_code == 403
    ok(client.post(f"{API}/authorisation-requests/{rid}/approve", json={"step_no": 1, "comment": "Looks good"}, headers=hr))
    stale = client.post(f"{API}/authorisation-requests/{rid}/approve", json={"step_no": 1}, headers=hr)
    assert stale.status_code == 400 and "already decided" in stale.json()["message"]
    ok(client.post(f"{API}/authorisation-requests/{rid}/approve", json={"step_no": 2}, headers=fin))
    done = ok(client.post(f"{API}/authorisation-requests/{rid}/approve", json={"step_no": 3}, headers=pmo))

    assert done["status"] == "APPROVED" and done["current_step_no"] is None
    assert [(s["step_no"], s["approver_label"], s["status"], s["decided_by_name"]) for s in done["steps"]] == [
        (1, "HR_MANAGERS", "APPROVED", "Name HR1"),
        (2, "FINANCE_MANAGERS", "APPROVED", "Name FIN1"),
        (3, "PMO", "APPROVED", "Name PMO1"),
    ]
    assert done["steps"][0]["comment"] == "Looks good"

    latest = ok(client.get(f"{API}/authorisation-requests/latest", params={"entity_type": "JOB", "entity_id": "42"}, headers=admin_headers))
    assert latest["id"] == rid and latest["status"] == "APPROVED"
    none = ok(client.get(f"{API}/authorisation-requests/latest", params={"entity_type": "JOB", "entity_id": "99"}, headers=admin_headers))
    assert none is None
    listed = ok(client.get(f"{API}/authorisation-requests", params={"status": "APPROVED"}, headers=admin_headers))
    assert [r["id"] for r in listed] == [rid]

    db.rollback()  # see the API's commits
    assert db.scalar(select(func.count()).select_from(OutboxEvent).where(OutboxEvent.aggregate_id == str(rid))) == 7


def test_viewing_rejecting_and_cancelling(client, admin_headers, job_setup, make_user):
    hr, fin = job_setup["HR1"], job_setup["FIN1"]
    make_user("PLAIN")
    plain = headers_for(client, "PLAIN")
    start = {"template_code": "JOB_PUBLISH", "entity_type": "JOB", "entity_id": "7"}
    rid = ok(client.post(f"{API}/authorisation-requests", json=start, headers=admin_headers), 201)["id"]

    # Approvers can view without READ; an unrelated user can't.
    assert ok(client.get(f"{API}/authorisation-requests/{rid}", headers=fin))["id"] == rid
    assert client.get(f"{API}/authorisation-requests/{rid}", headers=plain).status_code == 403
    latest = client.get(f"{API}/authorisation-requests/latest", params={"entity_type": "JOB", "entity_id": "7"}, headers=plain)
    assert latest.status_code == 403

    blank = client.post(f"{API}/authorisation-requests/{rid}/reject", json={"step_no": 1, "comment": "  "}, headers=hr)
    assert blank.status_code == 422
    rejected = ok(client.post(f"{API}/authorisation-requests/{rid}/reject", json={"step_no": 1, "comment": "Budget missing"}, headers=hr))
    assert rejected["status"] == "REJECTED"
    assert [s["status"] for s in rejected["steps"]] == ["REJECTED", "CANCELLED", "CANCELLED"]

    # A new request after rejection; the requester can cancel it, others can't.
    rid2 = ok(client.post(f"{API}/authorisation-requests", json=start, headers=admin_headers), 201)["id"]
    assert client.post(f"{API}/authorisation-requests/{rid2}/cancel", json={}, headers=plain).status_code == 403
    assert client.post(f"{API}/authorisation-requests/{rid2}/cancel", json={}, headers=hr).status_code == 403
    cancelled = ok(client.post(f"{API}/authorisation-requests/{rid2}/cancel", json={"reason": "Job closed"}, headers=admin_headers))
    assert cancelled["status"] == "CANCELLED" and cancelled["steps"][0]["comment"] == "Job closed"
    again = client.post(f"{API}/authorisation-requests/{rid2}/cancel", json={}, headers=admin_headers)
    assert again.status_code == 400

    mine = ok(client.get(f"{API}/authorisation-requests/mine", headers=admin_headers))
    assert [r["id"] for r in mine] == [rid2, rid]
