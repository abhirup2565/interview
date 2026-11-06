"""The IMAP mailbox (against a fake IMAP server object) and one poll of the intake loop."""

import imaplib

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.documents import LocalDocumentStorage
from app.intake import mailbox as mailbox_module
from app.intake.mailbox import ImapMailbox, InboundMailbox, MailboxError, RawMail
from app.intake.poller import poll_once
from app.models.intake import InboundEmail, InboundEmailStatus
from tests.mail_builder import build_mail


class FakeImap:
    """Records commands; serves two unread mails."""

    def __init__(self, mails, login_ok=True):
        self.mails, self.login_ok, self.commands = mails, login_ok, []

    def login(self, user, password):
        if not self.login_ok:
            raise imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")
        self.commands.append(("LOGIN", user))

    def select(self, folder):
        self.commands.append(("SELECT", folder))
        return "OK", [b"2"]

    def uid(self, command, *args):
        self.commands.append((command, *args))
        if command == "SEARCH":
            return "OK", [b" ".join(self.mails)]
        if command == "FETCH":
            return "OK", [(b"1 (UID " + args[0] + b" BODY[] {9}", self.mails[args[0]]), b")"]
        return "OK", [b""]

    def logout(self):
        self.commands.append(("LOGOUT",))


def test_imap_reads_unread_mails_without_marking_them_then_marks_them(monkeypatch):
    fake = FakeImap({b"7": b"raw-7", b"9": b"raw-9"})
    monkeypatch.setattr(mailbox_module.imaplib, "IMAP4_SSL", lambda host, port, timeout: fake)
    with ImapMailbox("imap.gmail.com", 993, "careers@company.test", "app-password") as box:
        mails = list(box.unread(limit=10))
        box.mark_processed("7")
    assert mails == [RawMail("7", b"raw-7"), RawMail("9", b"raw-9")]
    assert ("FETCH", b"7", "(BODY.PEEK[])") in fake.commands       # PEEK: reading doesn't mark it read
    assert ("STORE", "7", "+FLAGS", r"(\Seen)") in fake.commands    # marked only when asked
    assert fake.commands[-1] == ("LOGOUT",)


def test_a_wrong_password_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(mailbox_module.imaplib, "IMAP4_SSL", lambda host, port, timeout: FakeImap({}, login_ok=False))
    with pytest.raises(MailboxError, match="AUTHENTICATIONFAILED"):
        with ImapMailbox("imap.gmail.com", 993, "careers@company.test", "wrong"):
            pass


class ListMailbox(InboundMailbox):
    def __init__(self, mails):
        self.mails, self.processed = mails, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def unread(self, limit):
        return iter(self.mails[:limit])

    def mark_processed(self, uid):
        self.processed.append(uid)


def test_one_poll_records_every_mail_and_marks_it_read(db, tmp_path):
    box = ListMailbox([RawMail("1", build_mail(message_id="<a@x>")),
                       RawMail("2", build_mail(message_id="<b@x>", attachments=()))])
    assert poll_once(box, SessionLocal, LocalDocumentStorage(tmp_path), 5 * 1024 * 1024) == 2
    assert box.processed == ["1", "2"]
    statuses = dict(db.execute(select(InboundEmail.message_id, InboundEmail.status)).all())
    assert statuses == {"<a@x>": InboundEmailStatus.FORWARDED, "<b@x>": InboundEmailStatus.REJECTED}


def test_a_mail_that_fails_stays_unread(db, tmp_path, monkeypatch):
    from app.intake import poller

    def broken_receive(self, raw):
        raise RuntimeError("disk full")

    monkeypatch.setattr(poller.MailIntakeService, "receive", broken_receive)
    box = ListMailbox([RawMail("1", build_mail())])
    assert poll_once(box, SessionLocal, LocalDocumentStorage(tmp_path), 5 * 1024 * 1024) == 0
    assert box.processed == []   # tried again next poll
