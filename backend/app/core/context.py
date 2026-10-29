"""Per-request values set by the auth middleware from the access token."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

current_employee_id: ContextVar[str | None] = ContextVar("current_employee_id", default=None)
current_session_id: ContextVar[str | None] = ContextVar("current_session_id", default=None)


def get_current_employee_id() -> str | None:
    return current_employee_id.get()


def get_current_session_id() -> str | None:
    return current_session_id.get()


@contextmanager
def request_context(employee_id: str | None, session_id: str | None = None) -> Iterator[None]:
    """Set the current employee/session for the duration of the block."""
    employee_token = current_employee_id.set(employee_id)
    session_token = current_session_id.set(session_id)
    try:
        yield
    finally:
        current_session_id.reset(session_token)
        current_employee_id.reset(employee_token)
