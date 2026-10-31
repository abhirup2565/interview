from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.authorisation import AuthorisationRequest, AuthorisationTemplate, AuthorisationTemplateStep
from app.services.authorisation.authoriser_group_service import AuthoriserGroupService, normalize_code
from app.services.authorisation.authoriser_service import AuthoriserService

UNSET: Any = object()


class AuthorisationTemplateService:
    """Approval chains and their ordered steps. Steps are always numbered 1..n.

    Changing a template never affects approvals already in progress: each
    request keeps its own copy of the steps.
    """

    def __init__(self, db: Session):
        self.db = db
        self.authorisers = AuthoriserService(db)
        self.groups = AuthoriserGroupService(db)

    # ---------- Templates ----------

    def list_templates(self) -> list[AuthorisationTemplate]:
        return list(self.db.scalars(select(AuthorisationTemplate).order_by(AuthorisationTemplate.code)))

    def get_template(self, template_id: int) -> AuthorisationTemplate:
        template = self.db.get(AuthorisationTemplate, template_id)
        if template is None:
            raise NotFoundException(f"Authorisation template {template_id} not found")
        return template

    def get_by_code(self, code: str) -> AuthorisationTemplate | None:
        return self.db.scalar(
            select(AuthorisationTemplate).where(AuthorisationTemplate.code == normalize_code(code))
        )

    def create_template(self, code: str, description: str | None = None) -> AuthorisationTemplate:
        code = normalize_code(code)
        self._ensure_code_free(code)
        template = AuthorisationTemplate(code=code, description=description)
        template.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(template)
        return template

    def update_template(
        self, template_id: int, code: str | None = None, description: str | None = UNSET
    ) -> AuthorisationTemplate:
        template = self.get_template(template_id)
        if code is not None:
            code = normalize_code(code)
            if code != template.code:
                self._ensure_code_free(code, exclude_id=template_id)
        with transaction(self.db):
            if code is not None:
                template.code = code
            if description is not UNSET:
                template.description = description
            template.set_audit_mixin_on_update()
        return template

    def delete_template(self, template_id: int) -> None:
        """Delete the template and its steps. Blocked once it has approval history."""
        template = self.get_template(template_id)
        used = self.db.scalar(
            select(AuthorisationRequest.id).where(AuthorisationRequest.authorisation_template_id == template_id).limit(1)
        )
        if used is not None:
            raise ConflictException(f"Template {template.code} has approval requests and can't be deleted")
        with transaction(self.db):
            self.db.delete(template)

    # ---------- Steps ----------

    def get_step(self, step_id: int) -> AuthorisationTemplateStep:
        step = self.db.get(AuthorisationTemplateStep, step_id)
        if step is None:
            raise NotFoundException(f"Template step {step_id} not found")
        return step

    def add_step(
        self,
        template_id: int,
        is_group: bool,
        authoriser_group_id: int | None = None,
        authoriser_id: int | None = None,
        position: int | None = None,
    ) -> AuthorisationTemplateStep:
        """Add a step at the end, or at `position` (1-based), moving later steps down."""
        template = self.get_template(template_id)
        self._check_target(is_group, authoriser_group_id, authoriser_id)
        steps = list(template.steps)
        position = len(steps) + 1 if position is None else position
        if not 1 <= position <= len(steps) + 1:
            raise BadRequestException(f"Position must be between 1 and {len(steps) + 1}")

        step = AuthorisationTemplateStep(
            authorisation_template_id=template.id,
            step_no=self._temporary_number(steps, len(steps)),
            is_group=is_group,
            authoriser_group_id=authoriser_group_id if is_group else None,
            authoriser_id=None if is_group else authoriser_id,
        )
        step.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(step)
            steps.insert(position - 1, step)
            self._renumber(steps)
        self.db.refresh(template)
        return step

    def update_step(
        self,
        step_id: int,
        is_group: bool,
        authoriser_group_id: int | None = None,
        authoriser_id: int | None = None,
    ) -> AuthorisationTemplateStep:
        """Change who approves the step."""
        step = self.get_step(step_id)
        self._check_target(is_group, authoriser_group_id, authoriser_id)
        with transaction(self.db):
            step.is_group = is_group
            step.authoriser_group_id = authoriser_group_id if is_group else None
            step.authoriser_id = None if is_group else authoriser_id
            step.set_audit_mixin_on_update()
        self.db.refresh(step)
        return step

    def remove_step(self, step_id: int) -> None:
        """Remove the step; later steps move up so numbering stays 1..n."""
        step = self.get_step(step_id)
        template = self.get_template(step.authorisation_template_id)
        remaining = [other for other in template.steps if other.id != step.id]
        with transaction(self.db):
            template.steps.remove(step)  # delete-orphan removes the row
            self.db.flush()
            self._renumber(remaining)
        self.db.refresh(template)

    def reorder_steps(self, template_id: int, step_ids_in_order: Sequence[int]) -> AuthorisationTemplate:
        """Put the steps in the given order. The list must name every step exactly once."""
        template = self.get_template(template_id)
        by_id = {step.id: step for step in template.steps}
        if len(step_ids_in_order) != len(by_id) or set(step_ids_in_order) != set(by_id):
            raise BadRequestException(f"Give each of the template's {len(by_id)} step ids exactly once")
        with transaction(self.db):
            self._renumber([by_id[step_id] for step_id in step_ids_in_order])
        self.db.refresh(template)
        return template

    # ---------- Helpers ----------

    def _check_target(self, is_group: bool, group_id: int | None, authoriser_id: int | None) -> None:
        """Exactly one approver that matches is_group, and it must exist."""
        if is_group:
            if group_id is None or authoriser_id is not None:
                raise BadRequestException("A group step needs an authoriser group and no single authoriser")
            self.groups.get_group(group_id)
        else:
            if authoriser_id is None or group_id is not None:
                raise BadRequestException("A single-approver step needs an authoriser and no group")
            self.authorisers.get_authoriser(authoriser_id)

    @staticmethod
    def _temporary_number(steps: Sequence[AuthorisationTemplateStep], index: int) -> int:
        """A step number above every current one, so moves never clash with the unique (template, step_no)."""
        highest = max((step.step_no for step in steps), default=0)
        return highest + len(steps) + 1 + index

    def _renumber(self, ordered: list[AuthorisationTemplateStep]) -> None:
        """Number steps 1..n in the given order, in two passes inside the caller's transaction."""
        # Keyed by object, not database id: a new step only gets its id at the first flush.
        final = {id(step): number for number, step in enumerate(ordered, start=1)}
        changed = [step for step in ordered if step.step_no != final[id(step)]]
        if not changed:
            return
        existing = {id(step) for step in changed if step.id is not None}
        for index, step in enumerate(changed):
            step.step_no = self._temporary_number(ordered, index)
        self.db.flush()
        for step in changed:
            step.step_no = final[id(step)]
            if id(step) in existing:
                step.set_audit_mixin_on_update()
        self.db.flush()

    def _ensure_code_free(self, code: str, exclude_id: int | None = None) -> None:
        query = select(AuthorisationTemplate.id).where(AuthorisationTemplate.code == code)
        if exclude_id is not None:
            query = query.where(AuthorisationTemplate.id != exclude_id)
        if self.db.scalar(query) is not None:
            raise ConflictException(f"Authorisation template {code} already exists")
