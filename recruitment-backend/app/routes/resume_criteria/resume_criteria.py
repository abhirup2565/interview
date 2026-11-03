"""Resume shortlisting criteria: categories, criteria and groups.
Each has its own RBAC resource (READ / CREATE / UPDATE / DELETE)."""

from typing import Annotated

from fastapi import Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import ActionCode, ResourceCode
from app.core.router import StandardAPIRouter
from app.models.question_bank import SelectionCriteriaType
from app.routes.dependencies import require_permission
from app.schemas.resume_criteria.schemas import (
    ResumeCategoryCreate,
    ResumeCategoryOut,
    ResumeCriteriaCreate,
    ResumeCriteriaOut,
    ResumeCriteriaUpdate,
    ResumeGroupCreate,
    ResumeGroupItemAdd,
    ResumeGroupOrder,
    ResumeGroupOut,
    ResumeGroupUpdate,
)
from app.services.resume_criteria import (
    ResumeCriteriaCategoryService,
    ResumeCriteriaGroupService,
    ResumeCriteriaService,
)

IdPath = Annotated[int, Path(gt=0)]
CREATED = status.HTTP_201_CREATED
TAGS = ["Resume criteria"]


def allow(action: ActionCode, resource: ResourceCode):
    return [Depends(require_permission(action, resource))]


# ---------- Categories ----------

categories = StandardAPIRouter(prefix="/resume-criteria-categories", tags=TAGS)
CAT = ResourceCode.RESUME_CRITERIA_CATEGORY


def category_service(db: Session = Depends(get_db)) -> ResumeCriteriaCategoryService:
    return ResumeCriteriaCategoryService(db)


@categories.get("", response_model=list[ResumeCategoryOut], message="Categories fetched",
                dependencies=allow(ActionCode.READ, CAT))
def list_categories(service: ResumeCriteriaCategoryService = Depends(category_service)):
    return service.list_categories()


@categories.post("", response_model=ResumeCategoryOut, status_code=CREATED, message="Category created",
                 dependencies=allow(ActionCode.CREATE, CAT))
def create_category(payload: ResumeCategoryCreate, service: ResumeCriteriaCategoryService = Depends(category_service)):
    return service.create_category(payload.category)


@categories.patch("/{category_id}", response_model=ResumeCategoryOut, message="Category updated",
                  dependencies=allow(ActionCode.UPDATE, CAT))
def update_category(category_id: IdPath, payload: ResumeCategoryCreate,
                    service: ResumeCriteriaCategoryService = Depends(category_service)):
    return service.update_category(category_id, payload.category)


@categories.delete("/{category_id}", message="Category deleted", dependencies=allow(ActionCode.DELETE, CAT))
def delete_category(category_id: IdPath, service: ResumeCriteriaCategoryService = Depends(category_service)):
    service.delete_category(category_id)


# ---------- Criteria ----------

criteria = StandardAPIRouter(prefix="/resume-criteria", tags=TAGS)
CRI = ResourceCode.RESUME_CRITERIA


def criteria_service(db: Session = Depends(get_db)) -> ResumeCriteriaService:
    return ResumeCriteriaService(db)


@criteria.get("", response_model=list[ResumeCriteriaOut], message="Resume criteria fetched",
              dependencies=allow(ActionCode.READ, CRI))
def list_criteria(
    category_id: int | None = Query(None, gt=0),
    type_filter: SelectionCriteriaType | None = Query(None, alias="type"),
    search: str | None = Query(None, max_length=100),
    service: ResumeCriteriaService = Depends(criteria_service),
):
    rows = service.list_criteria(category_id=category_id, type=type_filter, search=search)
    return [ResumeCriteriaOut.build(row) for row in rows]


@criteria.post("", response_model=ResumeCriteriaOut, status_code=CREATED, message="Resume criterion created",
               dependencies=allow(ActionCode.CREATE, CRI))
def create_criteria(payload: ResumeCriteriaCreate, service: ResumeCriteriaService = Depends(criteria_service)):
    return ResumeCriteriaOut.build(
        service.create_criteria(payload.question, payload.type, payload.resume_criteria_category_id)
    )


@criteria.patch("/{criteria_id}", response_model=ResumeCriteriaOut, message="Resume criterion updated",
                dependencies=allow(ActionCode.UPDATE, CRI))
def update_criteria(criteria_id: IdPath, payload: ResumeCriteriaUpdate,
                    service: ResumeCriteriaService = Depends(criteria_service)):
    return ResumeCriteriaOut.build(service.update_criteria(criteria_id, **payload.model_dump(exclude_unset=True)))


@criteria.delete("/{criteria_id}", message="Resume criterion deleted", dependencies=allow(ActionCode.DELETE, CRI))
def delete_criteria(criteria_id: IdPath, service: ResumeCriteriaService = Depends(criteria_service)):
    service.delete_criteria(criteria_id)


# ---------- Groups ----------

groups = StandardAPIRouter(prefix="/resume-criteria-groups", tags=TAGS)
GRP = ResourceCode.RESUME_CRITERIA_GROUP


def group_service(db: Session = Depends(get_db)) -> ResumeCriteriaGroupService:
    return ResumeCriteriaGroupService(db)


@groups.get("", response_model=list[ResumeGroupOut], message="Resume criteria groups fetched",
            dependencies=allow(ActionCode.READ, GRP))
def list_groups(service: ResumeCriteriaGroupService = Depends(group_service)):
    return [ResumeGroupOut.build(group) for group in service.list_groups()]


@groups.get("/{group_id}", response_model=ResumeGroupOut, message="Resume criteria group fetched",
            dependencies=allow(ActionCode.READ, GRP))
def get_group(group_id: IdPath, service: ResumeCriteriaGroupService = Depends(group_service)):
    return ResumeGroupOut.build(service.get_group(group_id))


@groups.post("", response_model=ResumeGroupOut, status_code=CREATED, message="Resume criteria group created",
             dependencies=allow(ActionCode.CREATE, GRP))
def create_group(payload: ResumeGroupCreate, service: ResumeCriteriaGroupService = Depends(group_service)):
    return ResumeGroupOut.build(service.create_group(payload.code, payload.description))


@groups.patch("/{group_id}", response_model=ResumeGroupOut, message="Resume criteria group updated",
              dependencies=allow(ActionCode.UPDATE, GRP))
def update_group(group_id: IdPath, payload: ResumeGroupUpdate, service: ResumeCriteriaGroupService = Depends(group_service)):
    return ResumeGroupOut.build(service.update_group(group_id, **payload.model_dump(exclude_unset=True)))


@groups.delete("/{group_id}", message="Resume criteria group deleted", dependencies=allow(ActionCode.DELETE, GRP))
def delete_group(group_id: IdPath, service: ResumeCriteriaGroupService = Depends(group_service)):
    service.delete_group(group_id)


@groups.post("/{group_id}/criteria", response_model=ResumeGroupOut, message="Criterion added to group",
             dependencies=allow(ActionCode.UPDATE, GRP))
def add_group_criteria(group_id: IdPath, payload: ResumeGroupItemAdd,
                       service: ResumeCriteriaGroupService = Depends(group_service)):
    service.add_criteria(group_id, payload.resume_criteria_id)
    return ResumeGroupOut.build(service.get_group(group_id))


@groups.delete("/{group_id}/criteria/{criteria_id}", response_model=ResumeGroupOut,
               message="Criterion removed from group", dependencies=allow(ActionCode.UPDATE, GRP))
def remove_group_criteria(group_id: IdPath, criteria_id: IdPath,
                          service: ResumeCriteriaGroupService = Depends(group_service)):
    service.remove_criteria(group_id, criteria_id)
    return ResumeGroupOut.build(service.get_group(group_id))


@groups.put("/{group_id}/criteria/order", response_model=ResumeGroupOut, message="Criteria order saved",
            dependencies=allow(ActionCode.UPDATE, GRP))
def reorder_group_criteria(group_id: IdPath, payload: ResumeGroupOrder,
                           service: ResumeCriteriaGroupService = Depends(group_service)):
    return ResumeGroupOut.build(service.reorder(group_id, payload.resume_criteria_ids))


routers = [categories, criteria, groups]
