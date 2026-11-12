"""The CV as text: extracted from the PDF, with the candidate's name and contacts removed before
it's sent to the AI model, and the model's quotes checked against it.

- **Extracting:** pypdf reads the text layer. A scanned CV (an image of text) has none, so it's
  UNREADABLE: there's nothing to send (reading images would need OCR, later).
- **Removing personal details:** the criteria never need who the candidate is, and on Gemini's
  free tier what's sent may be used by Google. So the name (from Recruitment), email addresses and
  phone numbers become [NAME], [EMAIL], [PHONE]. Other details (employers, places) stay: the
  criteria need them.
- **Checking quotes:** the model must back every answer with an exact quote. A quote that isn't
  in the text it was sent is made up, so that answer counts as "not found".
"""

import io
import logging
import re
import unicodedata

from pypdf import PdfReader

logger = logging.getLogger(__name__)

MIN_LETTERS = 80  # fewer letters than this: no real text layer (a scan, or an empty PDF)

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# A phone number: an optional +, then 10 to 15 digits with spaces, dots, dashes or brackets
# between. (Shorter local numbers are left: the known phone from Recruitment is removed anyway.)
_PHONE = re.compile(r"(?<![\w])\+?\(?\d(?:[\s().-]*\d){9,14}(?![\w])")
# ...unless it's only years, e.g. "2015 - 2018 - 2021": dates matter for years of experience.
_ONLY_YEARS = re.compile(r"^(?:(?:19|20)\d\d[\s().-]*)+$")
_SPACES = re.compile(r"[ \t ]+")
_BLANK_LINES = re.compile(r"\n{3,}")


class UnreadableCv(Exception):
    """The PDF can't be read, or has no text layer."""


def extract_text(pdf: bytes, max_chars: int) -> str:
    try:
        reader = PdfReader(io.BytesIO(pdf))
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:  # broken or encrypted PDF
        raise UnreadableCv(f"The PDF could not be read ({type(exc).__name__})") from exc
    text = _tidy("\n".join(pages))
    if sum(ch.isalpha() for ch in text) < MIN_LETTERS:
        raise UnreadableCv("The PDF has no text to read (it may be a scanned image)")
    return text[:max_chars]


def _tidy(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\r", "\n")
    lines = [_SPACES.sub(" ", line).strip() for line in text.split("\n")]
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


def redact(text: str, first_name: str = "", last_name: str = "", email: str = "", phone: str = "") -> str:
    """The text without the candidate's name, email addresses and phone numbers."""
    for known, marker in ((email, "[EMAIL]"), (phone, "[PHONE]")):
        if known:
            text = text.replace(known, marker)  # exactly as Recruitment has it (the patterns below catch the rest)
    text = _EMAIL.sub("[EMAIL]", text)
    text = _PHONE.sub(lambda m: m.group() if _ONLY_YEARS.match(m.group()) else "[PHONE]", text)
    for name in {part for part in f"{first_name} {last_name}".split() if len(part) >= 2}:
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "[NAME]", text, flags=re.IGNORECASE)
    return text


def _comparable(text: str) -> str:
    """Lower case, one space between words, typographic quotes and dashes made plain."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = text.translate(str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "•": " "}))
    return " ".join(text.split())


def quote_is_in(quote: str | None, text: str) -> bool:
    """Is the model's quote really in the CV text? Spacing, case and quote marks may differ,
    the words may not. Leading/trailing dots and ellipses (a model's way of trimming) are ignored."""
    if not quote:
        return False
    wanted = _comparable(quote).strip(" .…\"'")
    return len(wanted) >= 3 and wanted in _comparable(text)
