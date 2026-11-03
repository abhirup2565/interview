# Import every model here so Base.metadata knows about all tables.
from app.models.auth import UserSession
from app.models.authorisation import (
    AuthorisationRequest,
    AuthorisationRequestStep,
    AuthorisationTemplate,
    AuthorisationTemplateStep,
    Authoriser,
    AuthoriserGroup,
    AuthoriserGroupMember,
)
from app.models.candidate import Candidate
from app.models.events import OutboxEvent
from app.models.job import (
    Job,
    JobAuthorisationHistory,
    JobQuestionAnswer,
    JobResumeCriteria,
    JobSelectionCriteria,
    JobStatus,
)
from app.models.question_bank import (
    Question,
    QuestionCategory,
    QuestionGroup,
    QuestionGroupQuestion,
    SelectionCriteria,
)
from app.models.resume_criteria import (
    ResumeCriteria,
    ResumeCriteriaCategory,
    ResumeCriteriaGroup,
    ResumeCriteriaGroupItem,
)
from app.models.role_access import Action, Resource, Role, RolePermission, UserRoleMapping
from app.models.user import User

__all__ = [
    "Action",
    "AuthorisationRequest",
    "AuthorisationRequestStep",
    "AuthorisationTemplate",
    "AuthorisationTemplateStep",
    "Authoriser",
    "AuthoriserGroup",
    "AuthoriserGroupMember",
    "Candidate",
    "Job",
    "JobAuthorisationHistory",
    "JobQuestionAnswer",
    "JobResumeCriteria",
    "JobSelectionCriteria",
    "JobStatus",
    "OutboxEvent",
    "Question",
    "QuestionCategory",
    "QuestionGroup",
    "QuestionGroupQuestion",
    "Resource",
    "ResumeCriteria",
    "ResumeCriteriaCategory",
    "ResumeCriteriaGroup",
    "ResumeCriteriaGroupItem",
    "Role",
    "RolePermission",
    "SelectionCriteria",
    "User",
    "UserRoleMapping",
    "UserSession",
]
