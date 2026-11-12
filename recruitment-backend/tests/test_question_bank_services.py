"""Question bank services: categories, questions, groups (ordered) and selection criteria."""

from decimal import Decimal

import pytest

from app.core.context import request_context
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.question_bank import SelectionCriteriaType
from app.models.job import JobQuestionAnswer
from app.services.job import CriteriaInput
from app.services.question_bank import (
    QuestionCategoryService,
    QuestionGroupService,
    QuestionService,
    SelectionCriteriaService,
)
from tests.job_helpers import audited, make_job, world  # noqa: F401


@pytest.fixture(autouse=True)
def signed_in():
    with request_context("ADMIN1", "s"):
        yield


def test_categories_and_questions(db):
    categories, questions = QuestionCategoryService(db), QuestionService(db)
    experience = categories.create_category("  Experience ")
    other = categories.create_category("Other")
    assert experience.category == "Experience" and experience.created_by == "ADMIN1"
    with pytest.raises(ConflictException):
        categories.create_category("Experience")
    with pytest.raises(ConflictException):
        categories.update_category(other.id, "Experience")
    with pytest.raises(BadRequestException):
        categories.create_category(" ")

    question = questions.create_question("Years in Python?", experience.id)
    with pytest.raises(NotFoundException):
        questions.create_question("Orphan?", 99999)
    questions.update_question(question.id, question_category_id=other.id)
    assert [q.id for q in questions.list_questions(category_id=other.id)] == [question.id]
    assert [q.id for q in questions.list_questions(search="python")] == [question.id]

    with pytest.raises(ConflictException, match="1 question"):
        categories.delete_category(other.id)
    categories.delete_category(experience.id)
    questions.delete_question(question.id)
    categories.delete_category(other.id)
    assert categories.list_categories() == []


def test_group_ordering_and_blocked_deletes(db):
    category = QuestionCategoryService(db).create_category("General")
    questions = QuestionService(db)
    a, b, c = (questions.create_question(text, category.id) for text in ("A?", "B?", "C?"))
    groups = QuestionGroupService(db)
    group = groups.create_group(" screening ")
    assert group.code == "SCREENING"
    with pytest.raises(ConflictException):
        groups.create_group("Screening")
    for question in (a, b, c):
        groups.add_question(group.id, question.id)
    with pytest.raises(ConflictException):
        groups.add_question(group.id, a.id)

    group = groups.reorder(group.id, [c.id, a.id, b.id])
    assert [link.question_id for link in group.questions] == [c.id, a.id, b.id]
    with pytest.raises(BadRequestException):
        groups.reorder(group.id, [c.id, a.id])

    with pytest.raises(ConflictException, match="group SCREENING"):
        questions.delete_question(a.id)
    groups.remove_question(group.id, a.id)
    questions.delete_question(a.id)
    with pytest.raises(NotFoundException):
        groups.remove_question(group.id, a.id)

    groups.update_group(group.id, description="First round")
    groups.delete_group(group.id)  # its question list goes, the questions stay
    assert {q.id for q in questions.list_questions()} == {b.id, c.id}


def test_rows_used_by_a_job_are_protected(world):
    db = world.db
    job = make_job(world, question_group_id=world.group.id)
    # Answers now come from elsewhere; a stored one still protects its question.
    db.add(audited(JobQuestionAnswer(job_id=job.id, question_id=world.q1.id, answer="Yes")))
    db.commit()
    world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.years.id, Decimal("1"), Decimal("4"), weightage=100)])

    with pytest.raises(ConflictException, match="used by 1 job"):
        QuestionGroupService(db).delete_group(world.group.id)
    criteria = SelectionCriteriaService(db)
    with pytest.raises(ConflictException, match="type can't change"):
        criteria.update_criteria(world.years.id, type=SelectionCriteriaType.WEIGHTED)
    criteria.update_criteria(world.years.id, question="Years of Python (total)")  # wording can change
    with pytest.raises(ConflictException, match="used by 1 job"):
        criteria.delete_criteria(world.years.id)

    groups = QuestionGroupService(db)
    groups.remove_question(world.group.id, world.q1.id)
    with pytest.raises(ConflictException, match="answered by 1 job"):
        QuestionService(db).delete_question(world.q1.id)

    unused = criteria.create_criteria("Unused", SelectionCriteriaType.YES_NO)
    criteria.update_criteria(unused.id, type=SelectionCriteriaType.RANGE)
    criteria.delete_criteria(unused.id)
    assert [c.type for c in criteria.list_criteria(type=SelectionCriteriaType.YES_NO)] == [SelectionCriteriaType.YES_NO]
