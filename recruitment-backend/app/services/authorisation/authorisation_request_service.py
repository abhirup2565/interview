from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.audit_mixin import utc_now
from app.core.context import get_current_employee_id
from app.core.database import transaction
from app.core.exceptions import BadRequestException, ConflictException, ForbiddenException, NotFoundException
from app.events import record_event
from app.models.authorisation import (
    AuthorisationRequest,
    AuthorisationRequestStep,
    AuthorisationStatus,
    AuthorisationStepStatus,
    Authoriser,
    AuthoriserGroupMember,
)
from app.models.user.user import User
from app.services.authorisation.authoriser_group_service import AuthoriserGroupService, normalize_code
from app.services.authorisation.authorisation_template_service import AuthorisationTemplateService
from app.services.authorisation.events import (
    AGGREGATE_TYPE,
    ApprovalRequested,
    AuthorisationEventType,
    RequestApproved,
    RequestCancelled,
    RequestRejected,
    StepApproved,
)

class AuthorisationRequestService:
    """Runs an approval chain for one record, step by step.

    - Group step: any one active member can decide it.
    - The requester may approve if they are an approver of the step, and one
      person may approve several steps of the same request.
    - A rejection ends the whole request.

    Each change also records an event in the outbox, in the same transaction;
    the OutboxDispatcher delivers it to observers (notifications etc.).
    """

    def __init__(self, db: Session):
        self.db = db
        self.templates = AuthorisationTemplateService(db)
        self.groups = AuthoriserGroupService(db)

    # ---------- Starting ----------

    def start_request(self, template_code: str, entity_type: str, entity_id: str | int) -> AuthorisationRequest:
        """Start approval of a record, e.g. ("JOB_PUBLISH", "JOB", 42)."""
        with transaction(self.db):
            return self.add_request(template_code, entity_type, entity_id)

    def add_request(self, template_code: str, entity_type: str, entity_id: str | int) -> AuthorisationRequest:
        """Like start_request, but inside the caller's transaction (nothing is committed here),
        so a feature can change its own record in the same commit, e.g. submitting a job."""
        template = self.templates.get_by_code(template_code)
        if template is None:
            raise NotFoundException(f"Authorisation template {normalize_code(template_code)} not found")
        if not template.steps:
            raise BadRequestException(f"Template {template.code} has no steps")
        entity_type = normalize_code(entity_type)
        entity_id = str(entity_id).strip()

        # Every step needs someone who can approve it now, or the request would be stuck.
        approvers = {step.step_no: self._approvers(step) for step in template.steps}
        for step in template.steps:
            if not approvers[step.step_no]:
                raise BadRequestException(f"Step {step.step_no} ({self._target_label(step)}) has no active approver")

        # Locks the matching index range, so two starts for one record can't both succeed.
        pending = self.db.scalar(
            select(AuthorisationRequest.id)
            .where(
                AuthorisationRequest.entity_type == entity_type,
                AuthorisationRequest.entity_id == entity_id,
                AuthorisationRequest.status == AuthorisationStatus.PENDING,
            )
            .with_for_update()
        )
        if pending is not None:
            raise ConflictException(f"{entity_type} {entity_id} already has a pending approval request")

        request = AuthorisationRequest(
            authorisation_template_id=template.id,
            entity_type=entity_type,
            entity_id=entity_id,
            status=AuthorisationStatus.PENDING,
            current_step_no=1,
        )
        request.set_audit_mixin_on_create()
        for template_step in template.steps:
            step = AuthorisationRequestStep(
                step_no=template_step.step_no,
                is_group=template_step.is_group,
                authoriser_group_id=template_step.authoriser_group_id,
                authoriser_id=template_step.authoriser_id,
                status=AuthorisationStepStatus.PENDING if template_step.step_no == 1 else AuthorisationStepStatus.WAITING,
            )
            step.set_audit_mixin_on_create()
            request.steps.append(step)
        self.db.add(request)
        self.db.flush()  # ids for the event
        self._record_approval_requested(request, request.steps[0], approvers[1])
        return request

    # ---------- Deciding ----------

    def approve(self, request_id: int, step_no: int, comment: str | None = None) -> AuthorisationRequest:
        """Approve the current step. `step_no` is the step the approver is looking at:
        if someone else decided it first, this fails instead of acting on the next step."""
        actor = self._actor()
        with transaction(self.db):
            request, step = self._lock_current_step(request_id, step_no, actor)
            now = utc_now()
            self._decide(step, AuthorisationStepStatus.APPROVED, actor, comment, now)
            record_event(
                self.db,
                AuthorisationEventType.STEP_APPROVED,
                AGGREGATE_TYPE,
                request.id,
                StepApproved(**self._base(request), step_no=step.step_no, decided_by=actor, comment=step.comment),
            )

            next_step = next((s for s in request.steps if s.step_no == step.step_no + 1), None)
            if next_step is None:
                request.status = AuthorisationStatus.APPROVED
                request.current_step_no = None
                request.completed_at = now
                request.set_audit_mixin_on_update()
                record_event(
                    self.db,
                    AuthorisationEventType.REQUEST_APPROVED,
                    AGGREGATE_TYPE,
                    request.id,
                    RequestApproved(**self._base(request), completed_at=now),
                )
            else:
                next_step.status = AuthorisationStepStatus.PENDING
                next_step.set_audit_mixin_on_update()
                request.current_step_no = next_step.step_no
                request.set_audit_mixin_on_update()
                self._record_approval_requested(request, next_step, self._approvers(next_step))
        return request

    def reject(self, request_id: int, step_no: int, comment: str) -> AuthorisationRequest:
        """Reject the current step. This ends the request; later steps are cancelled."""
        comment = (comment or "").strip()
        if not comment:
            raise BadRequestException("Give a reason for the rejection")
        actor = self._actor()
        with transaction(self.db):
            request, step = self._lock_current_step(request_id, step_no, actor)
            now = utc_now()
            self._decide(step, AuthorisationStepStatus.REJECTED, actor, comment, now)
            self._cancel_open_steps(request)
            request.status = AuthorisationStatus.REJECTED
            request.current_step_no = None
            request.completed_at = now
            request.set_audit_mixin_on_update()
            record_event(
                self.db,
                AuthorisationEventType.REQUEST_REJECTED,
                AGGREGATE_TYPE,
                request.id,
                RequestRejected(**self._base(request), step_no=step.step_no, decided_by=actor, comment=comment),
            )
        return request

    def cancel_request(self, request_id: int, reason: str | None = None) -> AuthorisationRequest:
        """Withdraw a pending request. Who may cancel is checked by the route's RBAC permission."""
        with transaction(self.db):
            return self.add_cancellation(request_id, reason)

    def add_cancellation(self, request_id: int, reason: str | None = None) -> AuthorisationRequest:
        """Like cancel_request, but inside the caller's transaction (nothing is committed here)."""
        reason = reason.strip() if reason and reason.strip() else None
        actor = get_current_employee_id()
        request = self._lock_request(request_id)
        if request.status != AuthorisationStatus.PENDING:
            raise BadRequestException(f"This request is already {request.status.value.lower()}")
        current = self._current_step(request)
        if current is not None and reason:
            current.comment = reason
        self._cancel_open_steps(request, include_pending=True)
        request.status = AuthorisationStatus.CANCELLED
        request.current_step_no = None
        request.completed_at = utc_now()
        request.set_audit_mixin_on_update()
        record_event(
            self.db,
            AuthorisationEventType.REQUEST_CANCELLED,
            AGGREGATE_TYPE,
            request.id,
            RequestCancelled(**self._base(request), cancelled_by=actor, reason=reason),
        )
        return request

    # ---------- Reading ----------

    def get_request(self, request_id: int) -> AuthorisationRequest:
        request = self.db.get(AuthorisationRequest, request_id)
        if request is None:
            raise NotFoundException(f"Approval request {request_id} not found")
        return request

    def list_requests(
        self,
        status: AuthorisationStatus | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        requested_by: str | None = None,
    ) -> list[AuthorisationRequest]:
        query = select(AuthorisationRequest).order_by(AuthorisationRequest.id.desc())
        if status is not None:
            query = query.where(AuthorisationRequest.status == status)
        if entity_type:
            query = query.where(AuthorisationRequest.entity_type == normalize_code(entity_type))
        if entity_id:
            query = query.where(AuthorisationRequest.entity_id == str(entity_id).strip())
        if requested_by:
            query = query.where(AuthorisationRequest.created_by == requested_by)
        return list(self.db.scalars(query))

    def latest_for_entity(self, entity_type: str, entity_id: str | int) -> AuthorisationRequest | None:
        return self.db.scalar(
            select(AuthorisationRequest)
            .where(
                AuthorisationRequest.entity_type == normalize_code(entity_type),
                AuthorisationRequest.entity_id == str(entity_id).strip(),
            )
            .order_by(AuthorisationRequest.id.desc())
            .limit(1)
        )

    def is_approved(self, entity_type: str, entity_id: str | int) -> bool:
        """True when the record's latest approval request is approved (e.g. before publishing a job)."""
        latest = self.latest_for_entity(entity_type, entity_id)
        return latest is not None and latest.status == AuthorisationStatus.APPROVED

    def pending_for(self, employee_id: str) -> list[AuthorisationRequest]:
        """Inbox: pending requests whose current step this employee can decide."""
        authoriser = self.db.scalar(
            select(Authoriser)
            .join(User, User.employee_id == Authoriser.employee_id)
            .where(Authoriser.employee_id == employee_id, Authoriser.is_active.is_(True), User.is_active.is_(True))
        )
        if authoriser is None:
            return []
        group_ids = select(AuthoriserGroupMember.authoriser_group_id).where(
            AuthoriserGroupMember.authoriser_id == authoriser.id
        )
        return list(
            self.db.scalars(
                select(AuthorisationRequest)
                .join(
                    AuthorisationRequestStep,
                    (AuthorisationRequestStep.authorisation_request_id == AuthorisationRequest.id)
                    & (AuthorisationRequestStep.step_no == AuthorisationRequest.current_step_no),
                )
                .where(
                    AuthorisationRequest.status == AuthorisationStatus.PENDING,
                    AuthorisationRequestStep.status == AuthorisationStepStatus.PENDING,
                    or_(
                        AuthorisationRequestStep.authoriser_id == authoriser.id,
                        AuthorisationRequestStep.authoriser_group_id.in_(group_ids),
                    ),
                )
                .order_by(AuthorisationRequest.id)
            )
        )

    def approvers_for_step(self, step: AuthorisationRequestStep) -> list[str]:
        """Employee ids who can decide the step right now."""
        return self._approvers(step)

    def can_decide(self, request: AuthorisationRequest, employee_id: str) -> bool:
        """Whether this employee can approve or reject the request's current step."""
        if request.status != AuthorisationStatus.PENDING:
            return False
        step = self._current_step(request)
        return step is not None and employee_id in self._approvers(step)

    # ---------- Helpers ----------

    @staticmethod
    def _actor() -> str:
        actor = get_current_employee_id()
        if actor is None:
            raise ForbiddenException("Sign in to approve or reject")
        return actor

    def _approvers(self, step) -> list[str]:
        """Works for template steps and request steps (same target columns)."""
        if step.is_group:
            return self.groups.active_member_employee_ids(step.authoriser_group_id)
        authoriser = self.db.get(Authoriser, step.authoriser_id)
        if authoriser is None or not authoriser.is_active or not authoriser.user.is_active:
            return []
        return [authoriser.employee_id]

    def _target_label(self, step) -> str:
        if step.is_group:
            return step.authoriser_group.code
        return f"{step.authoriser.user.name} ({step.authoriser.employee_id})"

    def _lock_request(self, request_id: int) -> AuthorisationRequest:
        """Lock the request row and reload it, so concurrent decisions run one at a time."""
        request = self.db.scalar(
            select(AuthorisationRequest)
            .where(AuthorisationRequest.id == request_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if request is None:
            raise NotFoundException(f"Approval request {request_id} not found")
        self.db.refresh(request, attribute_names=["steps"])
        return request

    def _lock_current_step(
        self, request_id: int, step_no: int, actor: str
    ) -> tuple[AuthorisationRequest, AuthorisationRequestStep]:
        request = self._lock_request(request_id)
        if request.status != AuthorisationStatus.PENDING:
            raise BadRequestException(f"This request is already {request.status.value.lower()}")
        step = self._current_step(request)
        if step is None or step.step_no != step_no:
            raise BadRequestException(f"Step {step_no} was already decided")
        if actor not in self._approvers(step):
            raise ForbiddenException(f"You are not an approver for step {step.step_no} ({self._target_label(step)})")
        return request, step

    @staticmethod
    def _current_step(request: AuthorisationRequest) -> AuthorisationRequestStep | None:
        return next(
            (
                step
                for step in request.steps
                if step.step_no == request.current_step_no and step.status == AuthorisationStepStatus.PENDING
            ),
            None,
        )

    @staticmethod
    def _decide(step, status: AuthorisationStepStatus, actor: str, comment: str | None, now) -> None:
        step.status = status
        step.decided_by = actor
        step.decided_at = now
        step.comment = comment.strip() if comment and comment.strip() else None
        step.set_audit_mixin_on_update()

    @staticmethod
    def _cancel_open_steps(request: AuthorisationRequest, include_pending: bool = False) -> None:
        open_statuses = {AuthorisationStepStatus.WAITING}
        if include_pending:
            open_statuses.add(AuthorisationStepStatus.PENDING)
        for step in request.steps:
            if step.status in open_statuses:
                step.status = AuthorisationStepStatus.CANCELLED
                step.set_audit_mixin_on_update()

    @staticmethod
    def _base(request: AuthorisationRequest) -> dict:
        return {
            "request_id": request.id,
            "template_code": request.template.code,
            "entity_type": request.entity_type,
            "entity_id": request.entity_id,
            "requested_by": request.created_by,
        }

    def _record_approval_requested(
        self, request: AuthorisationRequest, step: AuthorisationRequestStep, approvers: list[str]
    ) -> None:
        record_event(
            self.db,
            AuthorisationEventType.APPROVAL_REQUESTED,
            AGGREGATE_TYPE,
            request.id,
            ApprovalRequested(
                **self._base(request),
                step_no=step.step_no,
                is_group=step.is_group,
                authoriser_group_code=step.authoriser_group.code if step.is_group else None,
                approver_employee_ids=approvers,
            ),
        )
