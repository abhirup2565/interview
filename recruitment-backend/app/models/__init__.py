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
from app.models.application import Application, ApplicationStatus, ApplicationStatusCode
from app.models.candidate import Candidate, CandidateSource
from app.models.events import OutboxEvent, ProcessedEvent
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
    "Application",
    "ApplicationStatus",
    "ApplicationStatusCode",
    "Candidate",
    "CandidateSource",
    "Job",
    "JobAuthorisationHistory",
    "JobQuestionAnswer",
    "JobResumeCriteria",
    "JobSelectionCriteria",
    "JobStatus",
    "OutboxEvent",
    "ProcessedEvent",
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
