"""Turns one raw email into an application: the four fields, the sender and the PDF resume.

The mail body must contain (in any order, any letter case, ":" or "-" after the name):

    job id: JOB-2026-0011
    first name: Asha
    last name: Rao
    phone no: +91 98200 11111

and a PDF must be attached. The candidate's email is the sender's address.

How an email is built (MIME): a tree of *parts*. A typical application:

    multipart/mixed
    ├─ multipart/alternative       ← the body, twice:
    │  ├─ text/plain               ←   plain text (what we read)
    │  └─ text/html                ←   the same as HTML (used only if there's no plain text)
    └─ application/pdf             ← the attachment (Content-Disposition: attachment)

Python's `email` package parses the tree; this module only picks out what it needs. It never
raises for a bad mail: every problem is collected in `problems`, so the mail can be recorded
as rejected with a reason HR can read.
"""

import email
import email.policy
import email.utils
import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser

PDF_MAGIC = b"%PDF-"  # every PDF file starts with these bytes, whatever its name says

FIELD_NAMES = {
    "job id": "job_code",
    "first name": "first_name",
    "last name": "last_name",
    "phone no": "phone",
}
FIELD_LABELS = {"job_code": "job id", "first_name": "first name", "last_name": "last name", "phone": "phone no"}

# "Job ID: …", "first name - …", "Phone No.: …", "phone number: …"
_FIELD_LINE = re.compile(
    r"^\s*(job\s*id|first\s*name|last\s*name|phone(?:\s*(?:no\.?|number))?)\s*[:\-]\s*(.+?)\s*$",
    re.IGNORECASE,
)
_JOB_CODE = re.compile(r"^JOB-\d{4}-\d{4}$")
_NAME = re.compile(r"^[^\W\d_][^\d_]{0,99}$", re.UNICODE)  # letters, spaces, hyphens, apostrophes; no digits
# Where a quoted earlier message starts in a reply ("On Mon, … wrote:", "-----Original Message-----").
_REPLY_START = re.compile(r"^\s*(on .+ wrote:|-{2,}\s*original message\s*-{2,}|from: .+)$", re.IGNORECASE)


@dataclass
class Attachment:
    filename: str
    data: bytes


@dataclass
class ParsedMail:
    message_id: str
    from_address: str
    subject: str
    received_at: datetime
    fields: dict[str, str] = field(default_factory=dict)  # job_code, first_name, last_name, phone
    resume: Attachment | None = None
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def parse_mail(raw: bytes, max_resume_bytes: int) -> ParsedMail:
    message = email.message_from_bytes(raw, policy=email.policy.default)
    parsed = ParsedMail(
        message_id=_message_id(message, raw),
        from_address=_sender(message),
        subject=str(message.get("Subject", "") or "")[:500],
        received_at=_date(message),
    )
    if not parsed.from_address:
        parsed.problems.append("the sender's email address is missing or invalid")

    parsed.fields, field_problems = read_fields(body_text(message))
    parsed.problems.extend(field_problems)

    parsed.resume, resume_problem = find_resume(message, max_resume_bytes)
    if resume_problem:
        parsed.problems.append(resume_problem)
    return parsed


# ---------- Headers ----------

def _message_id(message, raw: bytes) -> str:
    """The mail's unique id (Message-ID header). Rarely missing; then a hash of the whole mail."""
    value = str(message.get("Message-ID", "") or "").strip()
    return value[:255] if value else f"<sha256-{hashlib.sha256(raw).hexdigest()}@no-message-id>"


def _sender(message) -> str:
    _, address = email.utils.parseaddr(str(message.get("From", "") or ""))
    address = address.strip().lower()
    return address if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", address) else ""


def _date(message) -> datetime:
    """When it was sent (Date header), in UTC without timezone, like the rest of the database."""
    try:
        sent = email.utils.parsedate_to_datetime(str(message.get("Date")))
        if sent.tzinfo is None:
            sent = sent.replace(tzinfo=timezone.utc)
        return sent.astimezone(timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError):
        return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------- Body ----------

class _TextFromHtml(HTMLParser):
    """Keeps the text of an HTML body, with a line break for each block element."""

    _BREAKS = {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in self._BREAKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        elif tag in self._BREAKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    extractor = _TextFromHtml()
    extractor.feed(html)
    return "".join(extractor.parts)


def body_text(message) -> str:
    """The plain-text body, or the HTML body turned into text; without any quoted earlier mail."""
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    text = part.get_content()
    if part.get_content_type() == "text/html":
        text = html_to_text(text)
    lines = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if _REPLY_START.match(line):
            break                       # everything below is the mail being replied to
        if line.lstrip().startswith(">"):
            continue                    # a quoted line
        lines.append(line)
    return "\n".join(lines)


def normalize_phone(value: str) -> str | None:
    """"+91 98200-11111" → "+919820011111". None unless it has 7–15 digits (the international limit)."""
    stripped = value.strip()
    digits = re.sub(r"\D", "", stripped)
    if not 7 <= len(digits) <= 15 or re.search(r"[^\d\s()+.\-]", stripped):
        return None
    return ("+" if stripped.startswith("+") else "") + digits


def read_fields(text: str) -> tuple[dict[str, str], list[str]]:
    """The four fields from the body; problems for each one missing or invalid."""
    found: dict[str, str] = {}
    for line in text.split("\n"):
        match = _FIELD_LINE.match(line)
        if not match:
            continue
        label = re.sub(r"\s+", " ", match.group(1).lower())
        label = "phone no" if label.startswith("phone") else label
        key = FIELD_NAMES[label]
        found.setdefault(key, match.group(2).strip())  # the first occurrence wins

    fields: dict[str, str] = {}
    problems: list[str] = []
    for key, label in FIELD_LABELS.items():
        value = found.get(key, "")
        if not value:
            problems.append(f"'{label}' is missing")
            continue
        if key == "job_code":
            value = value.upper()
            if not _JOB_CODE.match(value):
                problems.append(f"'{label}' must look like JOB-2026-0011")
                continue
        elif key == "phone":
            phone = normalize_phone(value)
            if phone is None:
                problems.append(f"'{label}' must be a phone number with 7 to 15 digits")
                continue
            value = phone
        elif not _NAME.match(value):
            problems.append(f"'{label}' must be letters only, up to 100 characters")
            continue
        fields[key] = value
    return fields, problems


# ---------- Attachment ----------

def _size(n: int) -> str:
    return f"{n // (1024 * 1024)} MB" if n >= 1024 * 1024 else f"{max(n // 1024, 1)} KB"


def find_resume(message, max_bytes: int) -> tuple[Attachment | None, str | None]:
    """The first attachment that really is a PDF (checked by its first bytes, not its name)."""
    fake_pdf = False
    for part in message.iter_attachments():
        data = part.get_payload(decode=True) or b""
        name = part.get_filename() or "resume.pdf"
        if data.startswith(PDF_MAGIC):
            if len(data) > max_bytes:
                return None, f"the PDF is larger than {_size(max_bytes)}"
            return Attachment(filename=name, data=data), None
        if name.lower().endswith(".pdf") or part.get_content_type() == "application/pdf":
            fake_pdf = True
    if fake_pdf:
        return None, "the attached file is named or labelled PDF but isn't a real PDF"
    return None, "no PDF resume is attached"
