"""Outgoing emails: queueing an invitation, its wording, sending, retries and failures, and how SMTP
errors are read. Gmail is never contacted: fakes stand in for the mailer and smtplib."""

import smtplib
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.events import EventEnvelope
from app.messaging import Consumer
from app.messaging.handlers import HANDLERS
from app.models.events import OutboxEvent
from app.models.outbound import OutboundEmail
from app.outbound import mailer as mailer_module
from app.outbound.mailer import MailSendError, SmtpMailer
from app.outbound.sender import OutboundSender
from app.outbound.templates import call_invitation

NOW = datetime(2026, 11, 14, 9, 0)
LINK = "http://localhost:5173/call/AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcdefg"
INVITATION = {
    "invitation_id": 7, "application_id": 10, "job_code": "JOB-2026-0002", "job_title": "Senior Backend Engineer",
    "candidate_first_name": "Asha", "candidate_last_name": "Rao", "candidate_email": "asha.rao@example.com",
    "link": LINK, "expires_at": "2026-11-21T09:00:00",
}


class FakeMailer:
    def __init__(self, error=None):
        self.error, self.sent = error, []

    def send(self, to, subject, text, html):
        if self.error:
            raise self.error
        self.sent.append((to, subject, text, html))
        return "<id@test>"


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


def queue(db, event_id="11111111-1111-1111-1111-111111111111", payload=None):
    body = EventEnvelope(event_id=event_id, event_type="invitation.created", payload=payload or INVITATION).model_dump_json().encode()
    outcome = Consumer(SessionLocal, HANDLERS).process(body)
    db.rollback()
    return outcome


def row(db) -> OutboundEmail:
    db.rollback()
    return db.scalar(select(OutboundEmail))


def events(db, event_type):
    db.rollback()
    return [EventEnvelope.model_validate(e.payload).payload for e in db.scalars(select(OutboxEvent)) if e.event_type == event_type]


def sender(mailer, clock):
    return OutboundSender(SessionLocal, mailer, retry_seconds=(30, 120), clock=clock)


def due(db, clock):
    clock.now = row(db).next_attempt_at + timedelta(seconds=1)


# ---------- Queueing ----------

def test_an_invitation_is_queued_once(db):
    assert queue(db) == "processed"
    email = row(db)
    assert (email.kind, email.reference_id, email.to_address, email.status) == ("CALL_INVITATION", 7, "asha.rao@example.com", "PENDING")
    assert email.subject == "Screening call for Senior Backend Engineer" and email.data["link"] == LINK
    assert email.created_by == "COMMS_AND_VOICE"
    assert queue(db) == "duplicate"                                            # the same message again
    assert queue(db, event_id="22222222-2222-2222-2222-222222222222") == "processed"  # a new event, same invitation
    db.rollback()
    assert len(db.scalars(select(OutboundEmail)).all()) == 1                   # still one email


def test_the_wording():
    subject, text, html = call_invitation(INVITATION)
    assert subject == "Screening call for Senior Backend Engineer"
    for part in (text, html):
        assert "Asha" in part and "Senior Backend Engineer" in part and "21 Nov 2026" in part
        assert "AI assistant" in part and "transcript" in part and "a person reviews it" in part
    assert LINK in text and f'href="{LINK}"' in html


def test_names_are_escaped_in_the_html():
    _, _, html = call_invitation({**INVITATION, "candidate_first_name": "<script>x</script>"})
    assert "<script>" not in html and "&lt;script&gt;" in html


# ---------- Sending ----------

def test_sent_reported_and_the_link_forgotten(db):
    clock, mailer = Clock(), FakeMailer()
    queue(db)
    due(db, clock)
    assert sender(mailer, clock).send_due() == 1

    [(to, subject, text, html)] = mailer.sent
    assert to == "asha.rao@example.com" and LINK in text
    email = row(db)
    assert (email.status, email.sent_at, email.attempts, email.modified_by) == ("SENT", clock.now, 0, "MAILER")
    assert email.data["link"] is None  # no working link kept once it's in the candidate's mailbox
    assert events(db, "invitation.emailed") == [{"invitation_id": 7, "sent_at": clock.now.isoformat(), "error": None}]
    assert sender(mailer, clock).send_due() == 0  # nothing sent twice


def test_a_temporary_error_is_retried_then_reported(db):
    clock = Clock()
    busy = FakeMailer(MailSendError("SMTP 421: try again later", retryable=True))
    queue(db)
    due(db, clock)

    sender(busy, clock).send_due()
    email = row(db)
    assert (email.status, email.attempts, email.next_attempt_at) == ("PENDING", 1, clock.now + timedelta(seconds=30))
    clock.now += timedelta(seconds=31)
    sender(busy, clock).send_due()
    clock.now += timedelta(seconds=121)
    sender(busy, clock).send_due()  # no waits left

    email = row(db)
    assert (email.status, email.attempts, email.data["link"]) == ("FAILED", 3, None)
    assert events(db, "invitation.email_failed") == [{"invitation_id": 7, "sent_at": None, "error": "SMTP 421: try again later"}]


def test_a_permanent_error_fails_at_once(db):
    clock = Clock()
    queue(db)
    due(db, clock)
    sender(FakeMailer(MailSendError("The mailbox refused the login (535)", retryable=False)), clock).send_due()
    email = row(db)
    assert (email.status, email.attempts) == ("FAILED", 1)
    assert events(db, "invitation.email_failed")[0]["error"] == "The mailbox refused the login (535)"


def test_a_retry_that_then_works(db):
    clock, mailer = Clock(), FakeMailer(MailSendError("timeout", retryable=True))
    queue(db)
    due(db, clock)
    s = sender(mailer, clock)
    s.send_due()
    mailer.error = None
    clock.now += timedelta(seconds=31)
    s.send_due()
    assert row(db).status == "SENT" and len(events(db, "invitation.emailed")) == 1


def test_an_unexpected_error_is_retried(db):
    clock = Clock()
    queue(db)
    due(db, clock)
    sender(FakeMailer(KeyError("bug")), clock).send_due()
    assert (row(db).status, row(db).last_error) == ("PENDING", "Unexpected error: KeyError")


# ---------- SMTP ----------

class FakeSMTP:
    error = None
    sent = []

    def __init__(self, host, port, timeout):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        if isinstance(FakeSMTP.error, smtplib.SMTPAuthenticationError):
            raise FakeSMTP.error

    def send_message(self, message):
        if FakeSMTP.error is not None and not isinstance(FakeSMTP.error, smtplib.SMTPAuthenticationError):
            raise FakeSMTP.error
        FakeSMTP.sent.append(message)


@pytest.fixture
def smtp(monkeypatch):
    FakeSMTP.error, FakeSMTP.sent = None, []
    monkeypatch.setattr(mailer_module.smtplib, "SMTP_SSL", FakeSMTP)
    return SmtpMailer("smtp.gmail.com", 465, "careers.test@gmail.com", "app-password", "HR Recruitment")


def test_smtp_builds_a_text_and_html_message(smtp):
    message_id = smtp.send("asha.rao@example.com", "Hello", "plain words", "<p>html words</p>")
    [message] = FakeSMTP.sent
    assert message["From"] == "HR Recruitment <careers.test@gmail.com>" and message["To"] == "asha.rao@example.com"
    assert message["Message-ID"] == message_id and message_id.endswith("@gmail.com>")
    assert [part.get_content_type() for part in message.iter_parts()] == ["text/plain", "text/html"]


@pytest.mark.parametrize("error, retryable", [
    (smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted"), False),
    (smtplib.SMTPRecipientsRefused({"x@y": (550, b"no such user")}), False),
    (smtplib.SMTPResponseException(421, b"Too many messages, try later"), True),
    (smtplib.SMTPResponseException(554, b"Message rejected"), False),
    (smtplib.SMTPServerDisconnected("Connection unexpectedly closed"), True),
    (TimeoutError("timed out"), True),
])
def test_smtp_errors_say_whether_to_try_again(smtp, error, retryable):
    FakeSMTP.error = error
    with pytest.raises(MailSendError) as caught:
        smtp.send("asha.rao@example.com", "Hello", "t", "<p>h</p>")
    assert caught.value.retryable is retryable
    assert "app-password" not in str(caught.value)  # the password never ends up in an error message
