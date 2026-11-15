"""Invitations: creating one (and its event for Notification), the link's public view, Notification's
answer, and expiry."""

from datetime import timedelta
from urllib.parse import urlparse

import pytest
from sqlalchemy import select

from app.calls.events import InvitationEmailed
from app.calls.invitations import InvitationService, hash_token
from app.core.exceptions import AppException, BadRequestException, ConflictException, NotFoundException
from app.events import EventEnvelope
from app.models.calls import Call, CallInvitation
from app.models.events import OutboxEvent
from tests.fakes import NOW, Clock, FakeRecruitment, call_input, down, not_found


def service(db, recruitment=None, clock=None):
    return InvitationService(db, recruitment or FakeRecruitment(), clock or Clock())


def created_events(db):
    db.rollback()
    return [EventEnvelope.model_validate(e.payload).payload for e in db.scalars(select(OutboxEvent))
            if e.event_type == "invitation.created"]


def token_of(event) -> str:
    return urlparse(event["link"]).path.rsplit("/", 1)[-1]


# ---------- Inviting ----------

def test_an_invitation_and_its_email_event(db):
    row = service(db).invite(10)

    assert (row.application_id, row.job_code, row.job_title, row.status) == (10, "JOB-2026-0002", "Senior Backend Engineer", "INVITED")
    assert row.expires_at == NOW + timedelta(days=7)
    [event] = created_events(db)
    assert {k: event[k] for k in ("invitation_id", "application_id", "job_title", "candidate_first_name",
                                  "candidate_last_name", "candidate_email")} == {
        "invitation_id": row.id, "application_id": 10, "job_title": "Senior Backend Engineer",
        "candidate_first_name": "Asha", "candidate_last_name": "Rao", "candidate_email": "asha.rao@example.com"}
    assert event["link"].startswith("http://localhost:5173/call/")
    # Only the token's hash is stored: the database alone can't rebuild the link.
    token = token_of(event)
    assert len(token) >= 40 and row.token_hash == hash_token(token) and token not in row.token_hash


def test_one_open_invitation_per_application(db):
    first = service(db).invite(10)
    with pytest.raises(ConflictException, match=f"open invitation \\(#{first.id}\\)"):
        service(db).invite(10)
    service(db).cancel(first.id)
    assert service(db).invite(10).id != first.id  # after cancelling, a new one


def test_an_expired_invitation_doesnt_block_a_new_one(db):
    clock = Clock()
    service(db, clock=clock).invite(10)
    clock.now += timedelta(days=8)
    assert service(db, clock=clock).invite(10).status == "INVITED"


@pytest.mark.parametrize("recruitment, error", [
    (FakeRecruitment(error=not_found()), NotFoundException),
    (FakeRecruitment(error=down()), AppException),
    (FakeRecruitment(call_input(questions=False, criteria=False)), BadRequestException),
])
def test_invitations_that_cant_be_made(db, recruitment, error):
    with pytest.raises(error):
        service(db, recruitment).invite(10)
    assert db.scalar(select(CallInvitation)) is None and created_events(db) == []


def test_recruitment_down_is_a_503(db):
    with pytest.raises(AppException) as caught:
        service(db, FakeRecruitment(error=down())).invite(10)
    assert caught.value.status_code == 503


# ---------- The link ----------

def test_what_the_link_shows(db):
    clock = Clock()
    service(db, clock=clock).invite(10)
    token = token_of(created_events(db)[0])

    view = service(db, clock=clock).public_view(token)
    assert (view["state"], view["job_title"]) == ("OPEN", "Senior Backend Engineer")
    assert set(view) == {"state", "job_title", "expires_at"}  # nothing about the candidate

    assert service(db, clock=clock).public_view("made-up-token-1234567890")["state"] == "NOT_FOUND"
    clock.now += timedelta(days=7)
    assert service(db, clock=clock).public_view(token)["state"] == "EXPIRED"


def test_a_cancelled_link_says_so(db):
    row = service(db).invite(10)
    token = token_of(created_events(db)[0])
    service(db).cancel(row.id)
    assert service(db).public_view(token)["state"] == "CANCELLED"
    with pytest.raises(ConflictException):
        service(db).cancel(row.id)


# ---------- Notification's answer ----------

def test_emailed_then_a_late_failure_doesnt_undo_a_started_call(db):
    row = service(db).invite(10)
    service(db).mark_emailed(InvitationEmailed(invitation_id=row.id, sent_at=NOW), failed=False)
    db.commit()
    db.refresh(row)
    assert (row.status, row.emailed_at, row.modified_by) == ("EMAILED", NOW, "NOTIFICATION")

    row.status = "STARTED"
    db.commit()
    service(db).mark_emailed(InvitationEmailed(invitation_id=row.id, error="late"), failed=True)
    db.commit()
    db.refresh(row)
    assert row.status == "STARTED"


def test_a_failed_email_keeps_the_reason(db):
    row = service(db).invite(10)
    service(db).mark_emailed(InvitationEmailed(invitation_id=row.id, error="SMTP 535: bad credentials"), failed=True)
    db.commit()
    db.refresh(row)
    assert (row.status, row.email_error) == ("EMAIL_FAILED", "SMTP 535: bad credentials")


def test_an_answer_for_an_unknown_invitation_is_ignored(db):
    service(db).mark_emailed(InvitationEmailed(invitation_id=999), failed=False)  # no error


# ---------- Expiry ----------

def test_expiry_skips_an_invitation_whose_call_is_running(db):
    clock = Clock()
    waiting = service(db, clock=clock).invite(10)
    talking = service(db, clock=clock).invite(11)
    finished = service(db, clock=clock).invite(12)
    db.add(Call(invitation_id=talking.id, application_id=11, started_at=NOW, model="m", created_at=NOW))
    finished.status = "COMPLETED"
    db.commit()

    clock.now += timedelta(days=7, seconds=1)
    assert service(db, clock=clock).expire_due() == 1
    db.expire_all()
    assert [db.get(CallInvitation, i).status for i in (waiting.id, talking.id, finished.id)] == ["EXPIRED", "INVITED", "COMPLETED"]
    assert service(db, clock=clock).expire_due() == 0
