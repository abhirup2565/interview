"""CV screening: reading a CV against a job's resume criteria, and scoring it.

    scoring.py   the points per answer and the score (our rules, plain code)
    cv_text.py   PDF → text, removing the candidate's name and contacts, checking quotes
    reader.py    the AI model that reads the CV (Gemini), behind the CvReader interface
    screener.py  the loop in the worker that screens PENDING applications
    events.py    the events this service consumes and publishes
"""
