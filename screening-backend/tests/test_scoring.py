"""The points per answer and the score (app/screening/scoring.py)."""

from decimal import Decimal

import pytest

from app.models.screening import CriterionOutcome as O
from app.models.screening import CriterionType as T
from app.models.screening import Suggestion
from app.screening.scoring import Criterion, Reading, score_criterion, suggest, total_score

DEGREE = Criterion(1, "Education", "Degree in CS", T.YES_NO, expected_yes_no=True, weightage=20)
YEARS = Criterion(2, "Experience", "Years of experience", T.RANGE, expected_min=Decimal(4), expected_max=Decimal(9), weightage=30)
PYTHON = Criterion(3, "Skills", "Python in production", T.WEIGHTED, expected_answer="PyTorch", weightage=50)
CERT_NOT_REQUIRED = Criterion(4, "Certifications", "Data certification", T.YES_NO, expected_yes_no=False)


def scored(criterion, **reading):
    result = score_criterion(criterion, Reading(found="f", evidence="e", **reading))
    return result.outcome, result.points, result.note


@pytest.mark.parametrize("level, expected", [
    ("FULL", (O.MET, Decimal("50.00"), None)),
    ("PARTIAL", (O.PARTLY_MET, Decimal("25.00"), None)),
    ("NONE", (O.NOT_FOUND, Decimal("0.00"), None)),
    (None, (O.NOT_FOUND, Decimal("0.00"), None)),
])
def test_weighted(level, expected):
    assert scored(PYTHON, level=level) == expected


def test_weighted_half_points_round_to_cents():
    odd = Criterion(5, "Skills", "SQL", T.WEIGHTED, weightage=15)
    assert scored(odd, level="PARTIAL")[1] == Decimal("7.50")


@pytest.mark.parametrize("value, expected", [
    (Decimal(2), (O.NOT_MET, Decimal("0.00"), "below range (2)")),
    (Decimal(4), (O.MET, Decimal("30.00"), None)),         # the minimum counts
    (Decimal("6.5"), (O.MET, Decimal("30.00"), None)),
    (Decimal(9), (O.MET, Decimal("30.00"), None)),         # so does the maximum
    (Decimal(12), (O.MET, Decimal("30.00"), "above range (12)")),  # over the max is no reason to fail
    (None, (O.NOT_FOUND, Decimal("0.00"), None)),
])
def test_range(value, expected):
    assert scored(YEARS, value=value) == expected


@pytest.mark.parametrize("answer, expected", [
    ("yes", (O.MET, Decimal("20.00"), None)),
    ("no", (O.NOT_MET, Decimal("0.00"), None)),
    ("unknown", (O.NOT_FOUND, Decimal("0.00"), None)),  # not found is never "no"
])
def test_yes_no_expecting_yes(answer, expected):
    assert scored(DEGREE, answer=answer) == expected


@pytest.mark.parametrize("answer", ["yes", "no", "unknown"])
def test_yes_no_expecting_no_is_not_required_and_never_counts(answer):
    outcome, points, _ = scored(CERT_NOT_REQUIRED, answer=answer)
    assert (outcome, points) == (O.NOT_REQUIRED, Decimal("0.00"))


def test_not_found_keeps_no_quote():
    result = score_criterion(PYTHON, Reading(level="NONE", found="nothing", evidence="made up"))
    assert (result.found, result.evidence) == (None, None)


# ---------- The worked example from the plan (pass mark 50) ----------

CRITERIA = [DEGREE, YEARS, PYTHON]


@pytest.mark.parametrize("readings, score, suggestion", [
    # A: "B.Tech CS", 6 years, PyTorch in a role
    ([Reading(answer="yes"), Reading(value=Decimal(6)), Reading(level="FULL")], Decimal("100.00"), Suggestion.PASS),
    # B: degree not mentioned, 12 years, Python but no PyTorch
    ([Reading(answer="unknown"), Reading(value=Decimal(12)), Reading(level="PARTIAL")], Decimal("55.00"), Suggestion.PASS),
    # C: "B.Sc CS", 2 years, PyTorch only listed in skills
    ([Reading(answer="yes"), Reading(value=Decimal(2)), Reading(level="PARTIAL")], Decimal("45.00"), Suggestion.BELOW),
])
def test_the_worked_example(readings, score, suggestion):
    results = [score_criterion(c, r) for c, r in zip(CRITERIA, readings)]
    assert total_score(CRITERIA, results) == score
    assert suggest(score, 50) == suggestion


def test_a_score_equal_to_the_pass_mark_passes():
    assert suggest(Decimal("50.00"), 50) == Suggestion.PASS
    assert suggest(Decimal("49.99"), 50) == Suggestion.BELOW


def test_no_pass_mark_means_score_only():
    assert suggest(Decimal(80), None) is None


def test_older_job_versions_are_scaled_to_100():
    """Before range criteria took a weightage: weighted 60 + 40, range without one."""
    criteria = [Criterion(1, "s", "a", T.WEIGHTED, weightage=60), Criterion(2, "s", "b", T.WEIGHTED, weightage=40),
                Criterion(3, "e", "years", T.RANGE, expected_min=Decimal(1), expected_max=Decimal(5))]
    results = [score_criterion(criteria[0], Reading(level="FULL")), score_criterion(criteria[1], Reading(level="PARTIAL")),
               score_criterion(criteria[2], Reading(value=Decimal(3)))]
    assert results[2].outcome == O.MET and results[2].points == Decimal("0.00")  # checked, no points
    assert total_score(criteria, results) == Decimal("80.00")


def test_nothing_with_a_weightage_means_no_score():
    assert total_score([CERT_NOT_REQUIRED], [score_criterion(CERT_NOT_REQUIRED, Reading(answer="yes"))]) is None
    assert total_score([], []) is None
