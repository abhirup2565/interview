"""The wording of the emails, as plain text and as simple HTML (mail apps show whichever they can)."""

from datetime import datetime
from html import escape


def call_invitation(data: dict) -> tuple[str, str, str]:
    """(subject, text, html) of an invitation to a screening call."""
    first_name, job_title, link = data["candidate_first_name"], data["job_title"], data["link"]
    expires = datetime.fromisoformat(str(data["expires_at"])).strftime("%d %b %Y")
    subject = f"Screening call for {job_title}"
    text = f"""Hi {first_name},

Thank you for applying for {job_title}. The next step is a short screening call (about 10 to 15
minutes) that you can take whenever it suits you, before {expires}:

{link}

Open the link on a computer or phone with a microphone, in a quiet place.
The call is with an AI assistant: it asks a few questions about your experience and availability,
and can answer basic questions about the role. We keep a written transcript of the call for our
recruitment team; a person reviews it and decides the next step.

If you'd rather not take the call this way, just reply to this email.

Best regards,
The Recruitment Team
"""
    html = f"""<p>Hi {escape(first_name)},</p>
<p>Thank you for applying for <strong>{escape(job_title)}</strong>. The next step is a short screening
call (about 10 to 15 minutes) that you can take whenever it suits you, before {escape(expires)}.</p>
<p><a href="{escape(link, quote=True)}">Start your screening call</a></p>
<p>Open the link on a computer or phone with a microphone, in a quiet place. The call is with an
<strong>AI assistant</strong>: it asks a few questions about your experience and availability, and can
answer basic questions about the role. We keep a written transcript of the call for our recruitment
team; a person reviews it and decides the next step.</p>
<p>If you'd rather not take the call this way, just reply to this email.</p>
<p>Best regards,<br>The Recruitment Team</p>
"""
    return subject, text, html
