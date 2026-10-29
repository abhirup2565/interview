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


ADMIN_ROLE = "ADMIN"
