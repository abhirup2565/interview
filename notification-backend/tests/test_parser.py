"""The mail parser: fields from the body, the sender, and the PDF resume."""

from app.intake.parser import normalize_phone, parse_mail
from tests.mail_builder import PDF, build_mail

MB = 1024 * 1024


def test_a_good_application():
    mail = parse_mail(build_mail(), 5 * MB)
    assert mail.ok, mail.problems
    assert mail.fields == {"job_code": "JOB-2026-0011", "first_name": "Asha", "last_name": "Rao", "phone": "+919820011111"}
    assert mail.from_address == "asha.rao@example.com"       # lower-cased; the display name is dropped
    assert mail.message_id == "<m1@example.com>"
    assert mail.resume.filename == "Asha_Rao_CV.pdf" and mail.resume.data == PDF
    assert mail.received_at.isoformat() == "2026-11-06T09:30:00"


def test_field_names_are_forgiving():
    body = "JOB ID - job-2026-0011\nFirst Name:  Ravi \nLast  name: D'Souza\nPhone Number: (022) 4000-1234"
    mail = parse_mail(build_mail(body=body), 5 * MB)
    assert mail.ok, mail.problems
    assert mail.fields == {"job_code": "JOB-2026-0011", "first_name": "Ravi", "last_name": "D'Souza", "phone": "02240001234"}


def test_missing_and_invalid_fields_are_all_reported():
    body = "job id: 2026-11\nfirst name: R2D2\nphone no: call me"
    mail = parse_mail(build_mail(body=body), 5 * MB)
    assert mail.problems == [
        "'job id' must look like JOB-2026-0011",
        "'first name' must be letters only, up to 100 characters",
        "'last name' is missing",
        "'phone no' must be a phone number with 7 to 15 digits",
    ]


def test_an_html_only_body_is_read_as_text():
    html = "<html><body><p>job id: JOB-2026-0011</p><div>first name: Asha</div>last name: Rao<br>phone no: 9820011111</body></html>"
    mail = parse_mail(build_mail(body=None, html=html), 5 * MB)
    assert mail.ok, mail.problems
    assert mail.fields["phone"] == "9820011111"


def test_quoted_replies_are_ignored():
    body = ("job id: JOB-2026-0011\nfirst name: Asha\nlast name: Rao\nphone no: 9820011111\n\n"
            "On Mon, 3 Nov 2026 at 10:00, HR <careers@company.test> wrote:\n> job id: JOB-2026-9999\n")
    assert parse_mail(build_mail(body=body), 5 * MB).fields["job_code"] == "JOB-2026-0011"
    only_quoted = "> job id: JOB-2026-0011\n> first name: Asha\n> last name: Rao\n> phone no: 9820011111"
    assert "'job id' is missing" in parse_mail(build_mail(body=only_quoted), 5 * MB).problems


def test_the_resume_must_be_a_real_pdf_within_the_size_limit():
    no_attachment = parse_mail(build_mail(attachments=()), 5 * MB)
    assert no_attachment.problems == ["no PDF resume is attached"]

    renamed = parse_mail(build_mail(attachments=((b"MZ\x90 not a pdf", "cv.pdf", "application/pdf"),)), 5 * MB)
    assert renamed.problems == ["the attached file is named or labelled PDF but isn't a real PDF"]

    word_only = parse_mail(build_mail(attachments=((b"PK\x03\x04", "cv.docx", "application/octet-stream"),)), 5 * MB)
    assert word_only.problems == ["no PDF resume is attached"]

    too_big = parse_mail(build_mail(attachments=((PDF + b"0" * 2048, "cv.pdf", "application/pdf"),)), 1024)
    assert too_big.problems == ["the PDF is larger than 1 KB"]

    second_is_pdf = parse_mail(build_mail(attachments=((b"hello", "note.txt", "text/plain"), (PDF, "cv.pdf", "application/pdf"))), 5 * MB)
    assert second_is_pdf.ok and second_is_pdf.resume.filename == "cv.pdf"


def test_sender_and_message_id_edge_cases():
    no_sender = parse_mail(build_mail(sender="not an address"), 5 * MB)
    assert "the sender's email address is missing or invalid" in no_sender.problems
    no_id = parse_mail(build_mail(message_id=None), 5 * MB)
    assert no_id.message_id.startswith("<sha256-")  # stable: the same mail always gets the same id


def test_phone_normalising():
    assert normalize_phone("+91 98200 11111") == "+919820011111"
    assert normalize_phone("123") is None             # too short
    assert normalize_phone("98200 11111 ext 4") is None  # letters
