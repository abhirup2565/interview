"""Structured logging: the JSON format, request ids and the per-request log line."""

import json
import logging

from app.core.context import RequestInfo, current_request, request_context
from app.core.logging_config import JsonFormatter, RequestContextFilter
from app.core.request_logging import REQUEST_ID_HEADER
from tests.conftest import ADMIN_ID


def format_record(message="hello", level=logging.INFO, exc_info=None, **extra):
    record = logging.LogRecord("app.test", level, __file__, 1, message, (), exc_info)
    for key, value in extra.items():
        setattr(record, key, value)
    RequestContextFilter().filter(record)
    return json.loads(JsonFormatter("svc").format(record))


def test_json_line_has_the_basics_and_extras():
    line = format_record("Job %s", job_code="JOB-1")
    assert line["level"] == "INFO"
    assert line["logger"] == "app.test"
    assert line["service"] == "svc"
    assert line["job_code"] == "JOB-1"
    assert line["timestamp"].endswith("+00:00")
    assert "request_id" not in line  # outside a request


def test_json_line_carries_the_request_and_user():
    token = current_request.set(RequestInfo("req-1", "GET", "/x"))
    try:
        with request_context("EMP001", "s1"):
            line = format_record()
    finally:
        current_request.reset(token)
    assert line["request_id"] == "req-1"
    assert line["employee_id"] == "EMP001"


def test_json_line_includes_the_exception():
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        line = format_record(level=logging.ERROR, exc_info=sys.exc_info())
    assert "ValueError: boom" in line["exception"]


def test_request_id_is_made_or_reused(client):
    made = client.get("/api/v1/health")
    assert len(made.headers[REQUEST_ID_HEADER]) == 32

    reused = client.get("/api/v1/health", headers={REQUEST_ID_HEADER: "abc-123"})
    assert reused.headers[REQUEST_ID_HEADER] == "abc-123"

    # Odd values are replaced, so they can't end up in the logs.
    odd = client.get("/api/v1/health", headers={REQUEST_ID_HEADER: "bad id\nwith newline"})
    assert odd.headers[REQUEST_ID_HEADER] != "bad id\nwith newline"


def test_each_request_is_logged_once(client, caplog):
    caplog.set_level(logging.DEBUG, logger="app.request")
    response = client.get("/api/v1/jobs", headers={REQUEST_ID_HEADER: "req-42"})
    assert response.status_code == 401

    [record] = [r for r in caplog.records if r.name == "app.request"]
    assert record.levelno == logging.WARNING  # 4xx
    assert (record.method, record.path, record.status) == ("GET", "/api/v1/jobs", 401)
    assert record.duration_ms >= 0
    assert record.request_id == "req-42"
    assert "authorization" not in json.dumps(vars(record), default=str).lower()


def test_signed_in_requests_log_who_called(client, admin_headers, caplog):
    caplog.set_level(logging.INFO, logger="app.request")
    assert client.get("/api/v1/auth/me", headers=admin_headers).status_code == 200
    [record] = [r for r in caplog.records if r.name == "app.request"]
    assert record.levelno == logging.INFO
    assert record.employee_id == ADMIN_ID
