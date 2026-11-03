from typing import Annotated

from fastapi import Depends, Path, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import NotFoundException
from app.core.rbac import ActionCode, ResourceCode
from app.core.router import StandardAPIRouter
from app.routes.dependencies import require_permission
from app.schemas.authorisation.template import StepCreate, StepOrder, StepTarget, TemplateCreate, TemplateOut, TemplateUpdate
from app.services.authorisation import AuthorisationTemplateService

router = StandardAPIRouter(prefix="/authorisation-templates", tags=["Authorisation: templates"])

IdPath = Annotated[int, Path(gt=0)]


def get_service(db: Session = Depends(get_db)) -> AuthorisationTemplateService:
    return AuthorisationTemplateService(db)


def allow(action: ActionCode):
    return [Depends(require_permission(action, ResourceCode.AUTHORISATION_TEMPLATE))]


def step_of(service: AuthorisationTemplateService, template_id: int, step_id: int):
    """The step, if it belongs to this template (404 otherwise)."""
    service.get_template(template_id)
    step = service.get_step(step_id)
    if step.authorisation_template_id != template_id:
        raise NotFoundException(f"Step {step_id} is not part of template {template_id}")
    return step


@router.get("", response_model=list[TemplateOut], message="Templates fetched successfully", dependencies=allow(ActionCode.READ))
def list_templates(service: AuthorisationTemplateService = Depends(get_service)):
    return [TemplateOut.build(template) for template in service.list_templates()]


@router.get("/{template_id}", response_model=TemplateOut, message="Template fetched successfully", dependencies=allow(ActionCode.READ))
def get_template(template_id: IdPath, service: AuthorisationTemplateService = Depends(get_service)):
    return TemplateOut.build(service.get_template(template_id))


@router.post(
    "",
    response_model=TemplateOut,
    status_code=status.HTTP_201_CREATED,
    message="Template created successfully",
    dependencies=allow(ActionCode.CREATE),
)
def create_template(payload: TemplateCreate, service: AuthorisationTemplateService = Depends(get_service)):
    return TemplateOut.build(service.create_template(payload.code, payload.description))


@router.patch("/{template_id}", response_model=TemplateOut, message="Template updated successfully", dependencies=allow(ActionCode.UPDATE))
def update_template(
    template_id: IdPath, payload: TemplateUpdate, service: AuthorisationTemplateService = Depends(get_service)
):
    changes = payload.model_dump(exclude_unset=True)
    return TemplateOut.build(service.update_template(template_id, **changes))


@router.delete("/{template_id}", message="Template deleted successfully", dependencies=allow(ActionCode.DELETE))
def delete_template(template_id: IdPath, service: AuthorisationTemplateService = Depends(get_service)):
    service.delete_template(template_id)


# ---------- Steps (each returns the whole template with the new numbering) ----------

@router.post(
    "/{template_id}/steps",
    response_model=TemplateOut,
    status_code=status.HTTP_201_CREATED,
    message="Step added successfully",
    dependencies=allow(ActionCode.UPDATE),
)
def add_step(template_id: IdPath, payload: StepCreate, service: AuthorisationTemplateService = Depends(get_service)):
    service.add_step(
        template_id,
        payload.is_group,
        authoriser_group_id=payload.authoriser_group_id,
        authoriser_id=payload.authoriser_id,
        position=payload.position,
    )
    return TemplateOut.build(service.get_template(template_id))


# Declared before "/{template_id}/steps/{step_id}" so "order" isn't read as a step id.
@router.put("/{template_id}/steps/order", response_model=TemplateOut, message="Steps reordered successfully", dependencies=allow(ActionCode.UPDATE))
def reorder_steps(template_id: IdPath, payload: StepOrder, service: AuthorisationTemplateService = Depends(get_service)):
    return TemplateOut.build(service.reorder_steps(template_id, payload.step_ids))


@router.patch(
    "/{template_id}/steps/{step_id}",
    response_model=TemplateOut,
    message="Step updated successfully",
    dependencies=allow(ActionCode.UPDATE),
)
def update_step(
    template_id: IdPath, step_id: IdPath, payload: StepTarget, service: AuthorisationTemplateService = Depends(get_service)
):
    step_of(service, template_id, step_id)
    service.update_step(
        step_id, payload.is_group, authoriser_group_id=payload.authoriser_group_id, authoriser_id=payload.authoriser_id
    )
    return TemplateOut.build(service.get_template(template_id))


@router.delete(
    "/{template_id}/steps/{step_id}",
    response_model=TemplateOut,
    message="Step removed successfully",
    dependencies=allow(ActionCode.UPDATE),
)
def remove_step(template_id: IdPath, step_id: IdPath, service: AuthorisationTemplateService = Depends(get_service)):
    step_of(service, template_id, step_id)
    service.remove_step(step_id)
    return TemplateOut.build(service.get_template(template_id))
