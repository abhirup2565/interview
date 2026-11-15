"""Built-in action and resource codes used to protect the API.
They must match the rows in seed/role_access/*.sql."""

from enum import StrEnum


class ActionCode(StrEnum):
    CREATE = "CREATE"
    READ = "READ"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    # Publish, hold, resume or cancel a job (editing and submitting need UPDATE).
    PUBLISH = "PUBLISH"


class ResourceCode(StrEnum):
    USER = "USER"
    ROLE = "ROLE"
    ACTION = "ACTION"
    RESOURCE = "RESOURCE"
    PERMISSION = "PERMISSION"
    USER_ROLE = "USER_ROLE"
    # Approval chains. Approving a step is not an RBAC permission: it depends on
    # being that step's authoriser or a member of its group.
    AUTHORISER = "AUTHORISER"
    AUTHORISER_GROUP = "AUTHORISER_GROUP"
    AUTHORISATION_TEMPLATE = "AUTHORISATION_TEMPLATE"
    AUTHORISATION_REQUEST = "AUTHORISATION_REQUEST"
    # Jobs. A job's selection criteria, question answers and the status list come under JOB.
    JOB = "JOB"
    # Question bank. Adding questions to a group comes under QUESTION_GROUP.
    QUESTION = "QUESTION"
    QUESTION_CATEGORY = "QUESTION_CATEGORY"
    QUESTION_GROUP = "QUESTION_GROUP"
    SELECTION_CRITERIA = "SELECTION_CRITERIA"
    # Resume shortlisting criteria. Adding criteria to a group comes under RESUME_CRITERIA_GROUP;
    # a job's own resume criteria settings come under JOB.
    RESUME_CRITERIA = "RESUME_CRITERIA"
    RESUME_CRITERIA_CATEGORY = "RESUME_CRITERIA_CATEGORY"
    RESUME_CRITERIA_GROUP = "RESUME_CRITERIA_GROUP"
    # Candidates and their applications (created from application mails; read-only for people).
    CANDIDATE = "CANDIDATE"
    APPLICATION = "APPLICATION"
    # Owned by the Notification service: the application mails it received.
    INBOUND_EMAIL = "INBOUND_EMAIL"
    # Owned by the Screening service: CV screening results (READ), re-running one (UPDATE).
    SCREENING = "SCREENING"
    # Owned by the comms_and_voice service: screening-call invitations (CREATE = invite, UPDATE =
    # cancel) and their transcripts (READ).
    COMMS = "COMMS"


# Resources that belong to *other* services. Permissions are managed here (role screens), but
# those services can't read this database, so a user's permissions on these resources are put
# into their access token ("perms" claim, e.g. ["INBOUND_EMAIL:READ"]). Keep it short: tokens
# travel with every request.
TOKEN_RESOURCES: frozenset[str] = frozenset({ResourceCode.INBOUND_EMAIL, ResourceCode.SCREENING, ResourceCode.COMMS})


ADMIN_ROLE = "ADMIN"
# Creates jobs and submits them for approval.
HR_RECRUITER_ROLE = "HR_RECRUITER"
