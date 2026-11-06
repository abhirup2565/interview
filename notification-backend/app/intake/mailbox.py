"""Where application mails come from. Today: an IMAP mailbox (Gmail). Other sources (Gmail API
with push, Microsoft Graph, an inbound-email webhook) can implement the same interface.

IMAP in four commands (what ImapMailbox does):

    LOGIN   user  app-password        (over SSL, port 993)
    SELECT  INBOX
    UID SEARCH UNSEEN                 → the ids of unread mails
    UID FETCH <id> (BODY.PEEK[])      → the whole raw mail; PEEK = don't mark it read yet
    UID STORE <id> +FLAGS (\\Seen)     → mark it read, only once it has been recorded

UIDs are the mailbox's stable ids for messages. Marking a mail read *after* recording it means
a crash in between only causes it to be read again, and the Message-ID check makes that harmless.
"""

import imaplib
import logging
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RawMail:
    uid: str
    raw: bytes


class InboundMailbox(ABC):
    """A source of application mails. Use as a context manager: `with mailbox: ...`."""

    @abstractmethod
    def __enter__(self) -> "InboundMailbox": ...

    @abstractmethod
    def __exit__(self, *exc) -> None: ...

    @abstractmethod
    def unread(self, limit: int) -> Iterator[RawMail]:
        """Unread mails, oldest first, without marking them read."""

    @abstractmethod
    def mark_processed(self, uid: str) -> None:
        """Mark one mail as handled (read), so it isn't returned again."""


class MailboxError(Exception):
    pass


class ImapMailbox(InboundMailbox):
    def __init__(self, host: str, port: int, username: str, password: str, folder: str = "INBOX", timeout: float = 30):
        self.host, self.port, self.folder, self.timeout = host, port, folder, timeout
        self.username, self.password = username, password
        self._imap: imaplib.IMAP4_SSL | None = None

    @classmethod
    def from_settings(cls, settings) -> "ImapMailbox":
        return cls(settings.MAIL_IMAP_HOST, settings.MAIL_IMAP_PORT, settings.MAIL_USERNAME,
                   settings.MAIL_APP_PASSWORD, settings.MAIL_FOLDER)

    def __enter__(self) -> "ImapMailbox":
        try:
            self._imap = imaplib.IMAP4_SSL(self.host, self.port, timeout=self.timeout)
            self._imap.login(self.username, self.password)
            status, _ = self._imap.select(self.folder)
        except (imaplib.IMAP4.error, OSError) as error:
            self.__exit__()
            raise MailboxError(f"Could not open {self.folder} on {self.host} as {self.username}: {error}") from error
        if status != "OK":
            self.__exit__()
            raise MailboxError(f"Folder {self.folder} not found on {self.host}")
        return self

    def __exit__(self, *exc) -> None:
        if self._imap is not None:
            try:
                self._imap.logout()
            except (imaplib.IMAP4.error, OSError):
                pass
            self._imap = None

    def unread(self, limit: int) -> Iterator[RawMail]:
        status, data = self._imap.uid("SEARCH", None, "UNSEEN")
        if status != "OK":
            raise MailboxError(f"Searching {self.folder} failed: {data}")
        uids = data[0].split()[:limit] if data and data[0] else []
        for uid in uids:
            status, parts = self._imap.uid("FETCH", uid, "(BODY.PEEK[])")
            raw = next((part[1] for part in parts or [] if isinstance(part, tuple)), None)
            if status != "OK" or raw is None:
                logger.warning("Could not fetch mail %s; it stays unread and is tried next time", uid)
                continue
            yield RawMail(uid=uid.decode(), raw=raw)

    def mark_processed(self, uid: str) -> None:
        self._imap.uid("STORE", uid, "+FLAGS", "(\\Seen)")
