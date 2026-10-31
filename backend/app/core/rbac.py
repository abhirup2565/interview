"""Built-in action and resource codes used to protect the API.
They must match the rows in seed/role_access/*.sql."""

from enum import StrEnum


class ActionCode(StrEnum):
    CREATE = "CREATE"
    READ = "READ"
    UPDATE = "UPDATE"
    DELETE = "DELETE"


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


ADMIN_ROLE = "ADMIN"
