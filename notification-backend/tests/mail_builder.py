"""Builds raw test emails, like a mail client would."""

from email.message import EmailMessage
from email.utils import format_datetime
from datetime import datetime, timezone

PDF = b"%PDF-1.4\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n"
GOOD_BODY = "Hello,\n\njob id: JOB-2026-0011\nfirst name: Asha\nlast name: Rao\nphone no: +91 98200 11111\n\nThanks"


def build_mail(body=GOOD_BODY, html=None, attachments=((PDF, "Asha_Rao_CV.pdf", "application/pdf"),),
               sender="Asha Rao <Asha.Rao@Example.com>", message_id="<m1@example.com>", subject="Application"):
    message = EmailMessage()
    message["From"] = sender
    message["To"] = "careers@company.test"
    message["Subject"] = subject
    message["Date"] = format_datetime(datetime(2026, 11, 6, 9, 30, tzinfo=timezone.utc))
    if message_id:
        message["Message-ID"] = message_id
    if body is not None:
        message.set_content(body)
        if html:
            message.add_alternative(html, subtype="html")
    elif html:
        message.set_content(html, subtype="html")
    for data, filename, content_type in attachments:
        maintype, subtype = content_type.split("/")
        message.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)
    return message.as_bytes()
