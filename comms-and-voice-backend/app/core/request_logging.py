"""Gives every request an id, writes one log line when it finishes and records its metrics.

The id comes from the caller's `X-Request-ID` header when it looks safe (so a gateway
or the frontend can pass one through), otherwise a new one is made. It is:
- stored in a context variable, so every log line written during the request has it,
- sent back in the response's `X-Request-ID` header, so a user can quote it in a bug report.

The final line has the method, path, status, duration and who called. Its level shows how
it went: INFO for success, WARNING for 4xx, ERROR for 5xx. Health checks and CORS
preflights are logged at DEBUG, so they don't flood the logs.

The same timing feeds the HTTP metrics (app/core/metrics.py), labelled by the route
template. Prometheus' own reads of /metrics are left out of both.
"""

import logging
import re
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.core.context import RequestInfo, current_request
from app.core.metrics import HTTP_IN_PROGRESS, METRICS_PATH, observe_request, route_template

logger = logging.getLogger("app.request")

REQUEST_ID_HEADER = "X-Request-ID"
_HEADER_KEY = REQUEST_ID_HEADER.lower().encode()
# A caller's id is used only if it is short and plain, so it can't inject odd text into logs.
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_QUIET_PATHS = frozenset({f"{settings.API_PREFIX}/health", METRICS_PATH})


def request_id_from(scope: Scope) -> str:
    for name, value in scope.get("headers", []):
        if name == _HEADER_KEY:
            candidate = value.decode("latin-1").strip()
            if _SAFE_ID.match(candidate):
                return candidate
            break
    return uuid.uuid4().hex


class RequestLogMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if scope["path"] == METRICS_PATH:  # Prometheus scraping: no id, log line or metrics
            await self.app(scope, receive, send)
            return

        info = RequestInfo(request_id=request_id_from(scope), method=scope["method"], path=scope["path"])
        token = current_request.set(info)
        in_progress = HTTP_IN_PROGRESS.labels(info.method)
        in_progress.inc()
        started = time.perf_counter()
        status = 500  # if the app fails before answering, it's reported as a server error

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = list(message.get("headers", []))
                headers.append((_HEADER_KEY, info.request_id.encode()))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            duration = time.perf_counter() - started
            in_progress.dec()
            observe_request(info.method, route_template(scope), status, duration)
            self._log(info, scope, status, duration * 1000)
            current_request.reset(token)

    @staticmethod
    def _log(info: RequestInfo, scope: Scope, status: int, duration_ms: float) -> None:
        if info.method == "OPTIONS" or info.path in _QUIET_PATHS:
            level = logging.DEBUG
        elif status >= 500:
            level = logging.ERROR
        elif status >= 400:
            level = logging.WARNING
        else:
            level = logging.INFO
        client = scope.get("client")
        logger.log(
            level,
            "%s %s %s %.1fms",
            info.method,
            info.path,
            status,
            duration_ms,
            extra={
                "event": "http_request",
                "method": info.method,
                "path": info.path,  # the path only: query strings can hold search text
                "status": status,
                "duration_ms": round(duration_ms, 1),
                "client_ip": client[0] if client else None,
                "employee_id": info.employee_id,
            },
        )
