"""Where an authoriser or group is still used, so deletes can explain why they're blocked."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.authorisation import AuthorisationRequestStep, AuthorisationTemplate, AuthorisationTemplateStep


def describe_usage(db: Session, *, authoriser_id: int | None = None, group_id: int | None = None) -> str | None:
    """A short description such as "template JOB_PUBLISH step 2", or None if unused."""
    template_query = (
        select(AuthorisationTemplate.code, AuthorisationTemplateStep.step_no)
        .join(AuthorisationTemplate, AuthorisationTemplate.id == AuthorisationTemplateStep.authorisation_template_id)
        .order_by(AuthorisationTemplate.code, AuthorisationTemplateStep.step_no)
    )
    request_query = select(func.count()).select_from(AuthorisationRequestStep)
    if authoriser_id is not None:
        template_query = template_query.where(AuthorisationTemplateStep.authoriser_id == authoriser_id)
        request_query = request_query.where(AuthorisationRequestStep.authoriser_id == authoriser_id)
    else:
        template_query = template_query.where(AuthorisationTemplateStep.authoriser_group_id == group_id)
        request_query = request_query.where(AuthorisationRequestStep.authoriser_group_id == group_id)

    uses = [f"template {code} step {step_no}" for code, step_no in db.execute(template_query)]
    request_steps = db.scalar(request_query) or 0
    if request_steps:
        uses.append(f"{request_steps} approval request step{'s' if request_steps != 1 else ''}")
    return ", ".join(uses) if uses else None
