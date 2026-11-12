"""The screening tables and the rules the database keeps."""

from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models.screening import (
    CriterionOutcome,
    CriterionType,
    Screening,
    ScreeningResult,
    ScreeningStatus,
    Suggestion,
)


def screening(**overrides):
    row = Screening(application_id=1, job_id=20, job_code="JOB-2026-0010", status=ScreeningStatus.PENDING)
    for name, value in overrides.items():
        setattr(row, name, value)
    row.set_audit_mixin_on_create("TEST")
    return row


def result(**overrides):
    row = ScreeningResult(resume_criteria_id=4, category="Skills", question="Python used in production",
                          type=CriterionType.WEIGHTED, expected_answer="PyTorch", weightage=40,
                          outcome=CriterionOutcome.MET, found="PyTorch in a role", evidence="Trained PyTorch models",
                          points=Decimal(40))
    for name, value in overrides.items():
        setattr(row, name, value)
    row.set_audit_mixin_on_create("TEST")
    return row


def expect_db_error(db, statement, params=None):
    with pytest.raises((IntegrityError, DBAPIError)):
        db.execute(text(statement), params or {})
        db.commit()
    db.rollback()


def test_a_screening_with_its_results(db):
    row = screening(status=ScreeningStatus.DONE, score=Decimal("55.00"), pass_mark=50, suggestion=Suggestion.PASS,
                    model="test-model")
    row.results = [result(), result(resume_criteria_id=9, type=CriterionType.RANGE, expected_answer=None,
                                    expected_min=Decimal(4), expected_max=Decimal(9), weightage=20,
                                    outcome=CriterionOutcome.MET, found="12 years", note="above range (12)",
                                    points=Decimal(20))]
    db.add(row)
    db.commit()

    saved = db.scalar(select(Screening))
    assert (saved.status, saved.score, saved.suggestion, saved.attempts) == ("DONE", Decimal("55.00"), "PASS", 0)
    assert [(r.type, r.outcome, r.points, r.note) for r in saved.results] == [
        ("WEIGHTED", "MET", Decimal("40.00"), None), ("RANGE", "MET", Decimal("20.00"), "above range (12)")]


def test_database_rules(db):
    db.add(screening())
    db.commit()
    screening_id = db.scalar(select(Screening.id))
    db.add(result(screening_id=screening_id))
    db.commit()

    expect_db_error(db, "INSERT INTO screenings (application_id, job_id, job_code, status, attempts, created_at) "
                        "VALUES (1, 2, 'J', 'PENDING', 0, NOW())")  # one screening per application
    expect_db_error(db, "UPDATE screenings SET status = 'MAYBE'")
    expect_db_error(db, "UPDATE screenings SET suggestion = 'GREAT'")
    expect_db_error(db, "UPDATE screenings SET score = 101")
    expect_db_error(db, "UPDATE screenings SET pass_mark = 0")
    expect_db_error(db, "UPDATE screening_results SET outcome = 'SORT_OF'")
    expect_db_error(db, "UPDATE screening_results SET points = -1")
    expect_db_error(db, "UPDATE screening_results SET weightage = 0")
    expect_db_error(db, "INSERT INTO screening_results (screening_id, resume_criteria_id, category, question, type, "
                        "outcome, points, created_at) VALUES (:s, 4, 'c', 'q', 'WEIGHTED', 'MET', 0, NOW())",
                    {"s": screening_id})  # one row per criterion

    # Deleting a screening removes its results.
    db.execute(text("DELETE FROM screenings"))
    db.commit()
    assert db.scalar(select(ScreeningResult)) is None
