"""Question bank: categories, questions, question groups and selection criteria.
Each has its own RBAC resource (READ / CREATE / UPDATE / DELETE)."""

from typing import Annotated

from fastapi import Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import ActionCode, ResourceCode
from app.core.router import StandardAPIRouter
from app.models.question_bank import SelectionCriteriaType
from app.routes.dependencies import require_permission
from app.schemas.question_bank.question_bank import (
    CategoryCreate,
    CategoryOut,
    CriteriaCreate,
    CriteriaOut,
    CriteriaUpdate,
    GroupCreate,
    GroupQuestionAdd,
    GroupQuestionOrder,
    GroupUpdate,
    QuestionCreate,
    QuestionGroupOut,
    QuestionOut,
    QuestionUpdate,
)
from app.services.question_bank import (
    QuestionCategoryService,
    QuestionGroupService,
    QuestionService,
    SelectionCriteriaService,
)

IdPath = Annotated[int, Path(gt=0)]
CREATED = status.HTTP_201_CREATED


def allow(action: ActionCode, resource: ResourceCode):
    return [Depends(require_permission(action, resource))]


# ---------- Categories ----------

categories = StandardAPIRouter(prefix="/question-categories", tags=["Question bank"])
CAT = ResourceCode.QUESTION_CATEGORY


def category_service(db: Session = Depends(get_db)) -> QuestionCategoryService:
    return QuestionCategoryService(db)


@categories.get("", response_model=list[CategoryOut], message="Categories fetched", dependencies=allow(ActionCode.READ, CAT))
def list_categories(service: QuestionCategoryService = Depends(category_service)):
    return service.list_categories()


@categories.post("", response_model=CategoryOut, status_code=CREATED, message="Category created",
                 dependencies=allow(ActionCode.CREATE, CAT))
def create_category(payload: CategoryCreate, service: QuestionCategoryService = Depends(category_service)):
    return service.create_category(payload.category)


@categories.patch("/{category_id}", response_model=CategoryOut, message="Category updated",
                  dependencies=allow(ActionCode.UPDATE, CAT))
def update_category(category_id: IdPath, payload: CategoryCreate,
                    service: QuestionCategoryService = Depends(category_service)):
    return service.update_category(category_id, payload.category)


@categories.delete("/{category_id}", message="Category deleted", dependencies=allow(ActionCode.DELETE, CAT))
def delete_category(category_id: IdPath, service: QuestionCategoryService = Depends(category_service)):
    service.delete_category(category_id)


# ---------- Questions ----------

questions = StandardAPIRouter(prefix="/questions", tags=["Question bank"])
QUE = ResourceCode.QUESTION


def question_service(db: Session = Depends(get_db)) -> QuestionService:
    return QuestionService(db)


@questions.get("", response_model=list[QuestionOut], message="Questions fetched", dependencies=allow(ActionCode.READ, QUE))
def list_questions(
    category_id: int | None = Query(None, gt=0),
    search: str | None = Query(None, max_length=100),
    service: QuestionService = Depends(question_service),
):
    return [QuestionOut.build(q) for q in service.list_questions(category_id=category_id, search=search)]


@questions.get("/{question_id}", response_model=QuestionOut, message="Question fetched",
               dependencies=allow(ActionCode.READ, QUE))
def get_question(question_id: IdPath, service: QuestionService = Depends(question_service)):
    return QuestionOut.build(service.get_question(question_id))


@questions.post("", response_model=QuestionOut, status_code=CREATED, message="Question created",
                dependencies=allow(ActionCode.CREATE, QUE))
def create_question(payload: QuestionCreate, service: QuestionService = Depends(question_service)):
    return QuestionOut.build(service.create_question(payload.question, payload.question_category_id))


@questions.patch("/{question_id}", response_model=QuestionOut, message="Question updated",
                 dependencies=allow(ActionCode.UPDATE, QUE))
def update_question(question_id: IdPath, payload: QuestionUpdate, service: QuestionService = Depends(question_service)):
    return QuestionOut.build(service.update_question(question_id, **payload.model_dump(exclude_unset=True)))


@questions.delete("/{question_id}", message="Question deleted", dependencies=allow(ActionCode.DELETE, QUE))
def delete_question(question_id: IdPath, service: QuestionService = Depends(question_service)):
    service.delete_question(question_id)


# ---------- Question groups ----------

groups = StandardAPIRouter(prefix="/question-groups", tags=["Question bank"])
GRP = ResourceCode.QUESTION_GROUP


def group_service(db: Session = Depends(get_db)) -> QuestionGroupService:
    return QuestionGroupService(db)


@groups.get("", response_model=list[QuestionGroupOut], message="Question groups fetched",
            dependencies=allow(ActionCode.READ, GRP))
def list_groups(service: QuestionGroupService = Depends(group_service)):
    return [QuestionGroupOut.build(g) for g in service.list_groups()]


@groups.get("/{group_id}", response_model=QuestionGroupOut, message="Question group fetched",
            dependencies=allow(ActionCode.READ, GRP))
def get_group(group_id: IdPath, service: QuestionGroupService = Depends(group_service)):
    return QuestionGroupOut.build(service.get_group(group_id))


@groups.post("", response_model=QuestionGroupOut, status_code=CREATED, message="Question group created",
             dependencies=allow(ActionCode.CREATE, GRP))
def create_group(payload: GroupCreate, service: QuestionGroupService = Depends(group_service)):
    return QuestionGroupOut.build(service.create_group(payload.code, payload.description))


@groups.patch("/{group_id}", response_model=QuestionGroupOut, message="Question group updated",
              dependencies=allow(ActionCode.UPDATE, GRP))
def update_group(group_id: IdPath, payload: GroupUpdate, service: QuestionGroupService = Depends(group_service)):
    return QuestionGroupOut.build(service.update_group(group_id, **payload.model_dump(exclude_unset=True)))


@groups.delete("/{group_id}", message="Question group deleted", dependencies=allow(ActionCode.DELETE, GRP))
def delete_group(group_id: IdPath, service: QuestionGroupService = Depends(group_service)):
    service.delete_group(group_id)


@groups.post("/{group_id}/questions", response_model=QuestionGroupOut, message="Question added to group",
             dependencies=allow(ActionCode.UPDATE, GRP))
def add_group_question(group_id: IdPath, payload: GroupQuestionAdd, service: QuestionGroupService = Depends(group_service)):
    service.add_question(group_id, payload.question_id)
    return QuestionGroupOut.build(service.get_group(group_id))


@groups.delete("/{group_id}/questions/{question_id}", response_model=QuestionGroupOut,
               message="Question removed from group", dependencies=allow(ActionCode.UPDATE, GRP))
def remove_group_question(group_id: IdPath, question_id: IdPath, service: QuestionGroupService = Depends(group_service)):
    service.remove_question(group_id, question_id)
    return QuestionGroupOut.build(service.get_group(group_id))


@groups.put("/{group_id}/questions/order", response_model=QuestionGroupOut, message="Question order saved",
            dependencies=allow(ActionCode.UPDATE, GRP))
def reorder_group_questions(group_id: IdPath, payload: GroupQuestionOrder,
                            service: QuestionGroupService = Depends(group_service)):
    return QuestionGroupOut.build(service.reorder(group_id, payload.question_ids))


# ---------- Selection criteria ----------

criteria = StandardAPIRouter(prefix="/selection-criteria", tags=["Question bank"])
CRI = ResourceCode.SELECTION_CRITERIA


def criteria_service(db: Session = Depends(get_db)) -> SelectionCriteriaService:
    return SelectionCriteriaService(db)


@criteria.get("", response_model=list[CriteriaOut], message="Selection criteria fetched",
              dependencies=allow(ActionCode.READ, CRI))
def list_criteria(
    type_filter: SelectionCriteriaType | None = Query(None, alias="type"),
    service: SelectionCriteriaService = Depends(criteria_service),
):
    return service.list_criteria(type=type_filter)


@criteria.post("", response_model=CriteriaOut, status_code=CREATED, message="Selection criterion created",
               dependencies=allow(ActionCode.CREATE, CRI))
def create_criteria(payload: CriteriaCreate, service: SelectionCriteriaService = Depends(criteria_service)):
    return service.create_criteria(payload.question, payload.type)


@criteria.patch("/{criteria_id}", response_model=CriteriaOut, message="Selection criterion updated",
                dependencies=allow(ActionCode.UPDATE, CRI))
def update_criteria(criteria_id: IdPath, payload: CriteriaUpdate,
                    service: SelectionCriteriaService = Depends(criteria_service)):
    return service.update_criteria(criteria_id, **payload.model_dump(exclude_unset=True))


@criteria.delete("/{criteria_id}", message="Selection criterion deleted", dependencies=allow(ActionCode.DELETE, CRI))
def delete_criteria(criteria_id: IdPath, service: SelectionCriteriaService = Depends(criteria_service)):
    service.delete_criteria(criteria_id)


routers = [categories, questions, groups, criteria]
