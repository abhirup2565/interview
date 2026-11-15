"""Sending an email. Today: Gmail over SMTP, from the same account the application mails arrive at.

SMTP is the protocol for *sending* mail (IMAP, used for reading, can't send):

    connect smtp.gmail.com:465 over SSL → LOGIN user app-password → hand over the message → QUIT

The app password is the one already used for reading (Google Account → App passwords); never the
account's normal password. Another provider (SendGrid, SES…) would be another Mailer.
"""

import smtplib
import socket
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from typing import Protocol


class MailSendError(Exception):
    """`retryable`: try again later (network, a temporary refusal); otherwise give up."""

    def __init__(self, message: str, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


class Mailer(Protocol):
    def send(self, to: str, subject: str, text: str, html: str) -> str:
        """Send one email; returns its Message-ID. Raises MailSendError."""


class SmtpMailer:
    def __init__(self, host: str, port: int, username: str, password: str, from_name: str, timeout: float = 30):
        self.host, self.port, self.timeout = host, port, timeout
        self.username, self.password, self.from_name = username, password, from_name

    @classmethod
    def from_settings(cls, settings) -> "SmtpMailer":
        return cls(settings.MAIL_SMTP_HOST, settings.MAIL_SMTP_PORT, settings.MAIL_USERNAME,
                   settings.MAIL_APP_PASSWORD, settings.MAIL_FROM_NAME)

    def send(self, to: str, subject: str, text: str, html: str) -> str:
        message = EmailMessage()
        message["From"] = formataddr((self.from_name, self.username))
        message["To"] = to
        message["Subject"] = subject
        message["Message-ID"] = make_msgid(domain=self.username.rpartition("@")[2] or None)
        message.set_content(text)
        message.add_alternative(html, subtype="html")
        try:
            with smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout) as smtp:
                smtp.login(self.username, self.password)
                smtp.send_message(message)
        except smtplib.SMTPAuthenticationError as exc:
            raise MailSendError(f"The mailbox refused the login ({exc.smtp_code}): check MAIL_USERNAME / MAIL_APP_PASSWORD",
                                retryable=False) from exc
        except smtplib.SMTPRecipientsRefused as exc:
            raise MailSendError(f"The address was refused: {to}", retryable=False) from exc
        except smtplib.SMTPResponseException as exc:
            # 4xx: try later (e.g. Gmail's sending limit); 5xx: a permanent refusal.
            raise MailSendError(f"SMTP {exc.smtp_code}: {exc.smtp_error.decode(errors='replace')[:200]}",
                                retryable=400 <= exc.smtp_code < 500) from exc
        except (smtplib.SMTPException, socket.timeout, OSError) as exc:
            raise MailSendError(f"Could not reach {self.host}: {type(exc).__name__}: {exc}"[:300], retryable=True) from exc
        return message["Message-ID"]
