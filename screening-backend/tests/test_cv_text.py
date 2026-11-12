"""PDF → text, removing the candidate's name and contacts, and checking the model's quotes."""

import pytest

from app.screening.cv_text import UnreadableCv, extract_text, quote_is_in, redact
from tests.pdf_builder import ASHA_CV, SCANNED_CV, text_pdf


def test_text_comes_out_of_the_pdf():
    text = extract_text(text_pdf(ASHA_CV), max_chars=10_000)
    assert "Trained PyTorch models for resume matching" in text
    assert text.splitlines()[0] == "Asha Rao"


def test_long_cvs_are_cut_to_the_limit():
    assert len(extract_text(text_pdf(ASHA_CV), max_chars=50)) == 50


@pytest.mark.parametrize("pdf", [
    pytest.param(text_pdf(SCANNED_CV), id="no text layer (a scan)"),
    pytest.param(text_pdf(["Page 1"]), id="hardly any text"),
    pytest.param(b"%PDF-1.4 this is not really a pdf", id="broken"),
])
def test_unreadable_pdfs(pdf):
    with pytest.raises(UnreadableCv):
        extract_text(pdf, max_chars=10_000)


def test_name_email_and_phone_are_removed():
    text = extract_text(text_pdf(ASHA_CV), max_chars=10_000)
    cleaned = redact(text, "Asha", "Rao", "asha.rao@example.com", "+919820011111")

    assert "Asha" not in cleaned and "Rao" not in cleaned
    assert "example.com" not in cleaned and "98200" not in cleaned
    assert cleaned.splitlines()[0] == "[NAME] [NAME]"
    assert "[EMAIL] | [PHONE] | Bengaluru" in cleaned
    # What the criteria need stays: employers, years, skills.
    assert "Example Analytics (2021 - 2025)" in cleaned
    assert "B.Tech in Computer Science, 2019" in cleaned


def test_other_emails_and_phone_numbers_go_too():
    cleaned = redact("Referee: j.doe@corp.co.in, (022) 2345-6789-01, call 98765 43210")
    assert cleaned == "Referee: [EMAIL], [PHONE], call [PHONE]"


def test_dates_are_not_mistaken_for_phone_numbers():
    assert redact("Worked 2015 - 2018 - 2021 at X") == "Worked 2015 - 2018 - 2021 at X"


def test_a_name_inside_another_word_stays():
    assert redact("Raoul joined Rao Ltd", "Asha", "Rao") == "Raoul joined [NAME] Ltd"


@pytest.mark.parametrize("quote, found", [
    ("Trained PyTorch models for resume matching", True),
    ("trained   pytorch MODELS for resume matching", True),        # spacing and case don't matter
    ("…served them on GPU instances in AWS.", True),                 # trimming marks are ignored
    ("Trained TensorFlow models for resume matching", False),        # different words: made up
    ("Led a team of 12 engineers", False),
    ("ok", False),                                                   # too short to mean anything
    ("", False),
    (None, False),
])
def test_quotes_are_checked_against_the_text(quote, found):
    text = extract_text(text_pdf(ASHA_CV), max_chars=10_000)
    assert quote_is_in(quote, text) is found
