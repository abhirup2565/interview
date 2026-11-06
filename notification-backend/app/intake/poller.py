"""Checks the mailbox every MAIL_POLL_SECONDS and records each unread mail.

Runs as a background task of the API process (like the outbox loop). Each mail gets its own
database session and its own trace ("mail.receive"), so one bad mail can't affect the others,
and the trace continues into Recruitment through the resume.received event.
"""

import asyncio
import logging
from collections.abc import Callable

from opentelemetry.trace import Status, StatusCode
from sqlalchemy.orm import Session

from app.core import telemetry
from app.documents import DocumentStorage
from app.intake.mailbox import InboundMailbox, MailboxError
from app.intake.service import MailIntakeService

logger = logging.getLogger(__name__)

MAILS_PER_POLL = 50  # a backlog is worked through over several polls


def poll_once(
    mailbox: InboundMailbox,
    session_factory: Callable[[], Session],
    storage: DocumentStorage,
    max_resume_bytes: int,
) -> int:
    """Record every unread mail; returns how many were handled. A mail that fails stays unread."""
    handled = 0
    with mailbox:
        for mail in mailbox.unread(MAILS_PER_POLL):
            with telemetry.tracer.start_as_current_span("mail.receive", attributes={"mail.uid": mail.uid}) as span:
                db = session_factory()
                try:
                    MailIntakeService(db, storage, max_resume_bytes).receive(mail.raw)
                except Exception as error:
                    span.record_exception(error)
                    span.set_status(Status(StatusCode.ERROR, type(error).__name__))
                    logger.exception("Could not record mail %s; it stays unread and is tried again", mail.uid)
                    continue
                finally:
                    db.close()
            mailbox.mark_processed(mail.uid)
            handled += 1
    return handled


async def run_intake_loop(
    mailbox_factory: Callable[[], InboundMailbox],
    session_factory: Callable[[], Session],
    storage: DocumentStorage,
    max_resume_bytes: int,
    interval_seconds: float,
) -> None:
    while True:
        try:
            handled = await asyncio.to_thread(poll_once, mailbox_factory(), session_factory, storage, max_resume_bytes)
            if handled:
                logger.info("Read %s application mail(s)", handled)
        except MailboxError as error:
            logger.error("Mailbox unavailable: %s", error)  # wrong password, network, ...: try next time
        except Exception:
            logger.exception("Mail intake failed")
        await asyncio.sleep(interval_seconds)
