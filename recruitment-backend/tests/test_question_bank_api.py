"""Question bank HTTP API: CRUD, group ordering and blocked deletes."""

from tests.test_rbac_api import API


def ok(response, code=200):
    assert response.status_code == code, response.json()
    return response.json()["data"]


def test_question_bank_crud(client, admin_headers):
    h = admin_headers
    category = ok(client.post(f"{API}/question-categories", json={"category": " Experience "}, headers=h), 201)
    assert category["category"] == "Experience" and category["created_by"]
    assert client.post(f"{API}/question-categories", json={"category": "Experience"}, headers=h).status_code == 409
    renamed = ok(client.patch(f"{API}/question-categories/{category['id']}", json={"category": "Background"}, headers=h))
    assert renamed["category"] == "Background"

    a, b = (ok(client.post(f"{API}/questions", json={"question": text, "question_category_id": category["id"]},
                           headers=h), 201) for text in ("A?", "B?"))
    assert a["category"] == "Background"
    assert client.post(f"{API}/questions", json={"question": "C?", "question_category_id": 99999},
                       headers=h).status_code == 404
    assert client.patch(f"{API}/questions/{a['id']}", json={}, headers=h).status_code == 422
    assert ok(client.patch(f"{API}/questions/{a['id']}", json={"question": "A2?"}, headers=h))["question"] == "A2?"
    assert [q["id"] for q in ok(client.get(f"{API}/questions", params={"search": "B"}, headers=h))] == [b["id"]]

    group = ok(client.post(f"{API}/question-groups", json={"code": "screening", "description": "First"}, headers=h), 201)
    assert group["code"] == "SCREENING"
    for question in (a, b):
        group = ok(client.post(f"{API}/question-groups/{group['id']}/questions", json={"question_id": question["id"]},
                               headers=h))
    group = ok(client.put(f"{API}/question-groups/{group['id']}/questions/order",
                          json={"question_ids": [b["id"], a["id"]]}, headers=h))
    assert [q["question_id"] for q in group["questions"]] == [b["id"], a["id"]]
    assert client.put(f"{API}/question-groups/{group['id']}/questions/order", json={"question_ids": [a["id"]]},
                      headers=h).status_code == 400

    blocked = client.delete(f"{API}/questions/{a['id']}", headers=h)
    assert blocked.status_code == 409 and "SCREENING" in blocked.json()["message"]
    assert client.delete(f"{API}/question-categories/{category['id']}", headers=h).status_code == 409
    group = ok(client.delete(f"{API}/question-groups/{group['id']}/questions/{a['id']}", headers=h))
    assert [q["question_id"] for q in group["questions"]] == [b["id"]]
    ok(client.delete(f"{API}/questions/{a['id']}", headers=h))
    ok(client.delete(f"{API}/question-groups/{group['id']}", headers=h))

    criterion = ok(client.post(f"{API}/selection-criteria", json={"question": "Years?", "type": "RANGE"}, headers=h), 201)
    assert ok(client.patch(f"{API}/selection-criteria/{criterion['id']}", json={"type": "YES_NO"}, headers=h))["type"] == "YES_NO"
    assert client.post(f"{API}/selection-criteria", json={"question": "Bad", "type": "MAYBE"}, headers=h).status_code == 422
    assert len(ok(client.get(f"{API}/selection-criteria", params={"type": "YES_NO"}, headers=h))) == 1
    ok(client.delete(f"{API}/selection-criteria/{criterion['id']}", headers=h))
