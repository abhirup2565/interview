"""Per-request values: who is calling (set by the auth middleware from the access token)
and which request this is (set by the request-log middleware, used in every log line)."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class RequestInfo:
    """The request being handled. Mutable, so inner layers can add to it (e.g. who signed in)
    and the request-log middleware still sees it when it writes the final line."""

    request_id: str
    method: str
    path: str
    employee_id: str | None = None


current_employee_id: ContextVar[str | None] = ContextVar("current_employee_id", default=None)
current_session_id: ContextVar[str | None] = ContextVar("current_session_id", default=None)
current_request: ContextVar[RequestInfo | None] = ContextVar("current_request", default=None)


def get_current_request() -> RequestInfo | None:
    return current_request.get()


def get_current_employee_id() -> str | None:
    return current_employee_id.get()


def get_current_session_id() -> str | None:
    return current_session_id.get()


@contextmanager
def request_context(employee_id: str | None, session_id: str | None = None) -> Iterator[None]:
    """Set the current employee/session for the duration of the block."""
    employee_token = current_employee_id.set(employee_id)
    session_token = current_session_id.set(session_id)
    request = current_request.get()
    if request is not None and employee_id is not None:
        request.employee_id = employee_id
    try:
        yield
    finally:
        current_session_id.reset(session_token)
        current_employee_id.reset(employee_token)
