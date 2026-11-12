"""Prometheus metrics: numbers the app keeps in memory and shows at GET /metrics.

Prometheus reads (scrapes) /metrics every 15 s and stores each value with a timestamp,
so it can draw graphs and answer "how many / how fast" over time.

The three kinds used here:
- Counter   only goes up (requests served, job status changes). Graphs use its rate:
            rate(http_requests_total[5m]) = requests per second over the last 5 minutes.
- Gauge     goes up and down (requests in progress right now, events waiting).
- Histogram counts observations into buckets (≤ 5 ms, ≤ 10 ms, … ≤ 10 s), so Prometheus
            can estimate percentiles: "95% of requests finished within 120 ms".

Labels split a metric into series, e.g. one per route and status. Every combination is
stored separately, so labels must have few possible values: a route *template*
("/api/v1/jobs/{job_id}") is fine, a real path ("/api/v1/jobs/14") or a user id is not.

The client library also adds process_* (CPU, memory, open files; on Linux) and
python_gc_* metrics on its own.
"""

import logging

from opentelemetry import trace
from prometheus_client import REGISTRY, Counter, Gauge, Histogram
from prometheus_client.exposition import choose_encoder
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector
from sqlalchemy import func, select
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import Scope

logger = logging.getLogger(__name__)

METRICS_PATH = "/metrics"
UNMATCHED_ROUTE = "unmatched"  # 404s for unknown paths share one label value

# ---------- HTTP (the "RED" metrics: Rate, Errors, Duration) ----------

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "HTTP requests answered, by method, route template and status code.",
    ["method", "route", "status_code"],
)
HTTP_DURATION = Histogram(
    "http_request_duration_seconds",
    "Time to answer an HTTP request, by method and route template.",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
HTTP_IN_PROGRESS = Gauge(
    "http_requests_in_progress",
    "HTTP requests being handled right now.",
    ["method"],
)

# ---------- Business ----------

JOB_STATUS_CHANGES = Counter(
    "job_status_changes_total",
    "Job status changes, e.g. DRAFT -> PENDING_APPROVAL. from_status is NEW for a new job.",
    ["from_status", "to_status"],
)
APPLICATIONS_RECEIVED = Counter(
    "applications_received_total",
    "Application mails handled: accepted (new application), duplicate (already applied) or rejected (job not open).",
    ["outcome"],
)
MESSAGES_PUBLISHED = Counter(
    "messages_published_total",
    "Events published to RabbitMQ (confirmed by the broker), by event type.",
    ["event_type"],
)
MESSAGES_CONSUMED = Counter(
    "messages_consumed_total",
    "Messages taken from this service's queue: processed, duplicate (already handled), ignored (no handler) or failed.",
    ["event_type", "outcome"],
)
SERVICE_KEY_FETCHES = Counter(
    "service_token_key_fetches_total",
    "Fetches of another service's public token keys (its JWKS), e.g. Screening's: ok or failed.",
    ["issuer", "outcome"],
)
SERVICE_TOKENS = Counter(
    "service_tokens_total",
    "Service tokens checked on /internal routes: accepted or refused (bad, expired, unknown issuer...).",
    ["outcome"],
)
OUTBOX_DELIVERIES = Counter(
    "outbox_deliveries_total",
    "Outbox events handed to observers: delivered, retry (failed, will try again) or failed (gave up).",
    ["outcome"],
)

# A labelled series only exists after its first .inc(), so Prometheus would first see it
# already at 1 and rate()/increase() would miss that first event. Creating the known
# label combinations up front makes them start at 0.
JOB_TRANSITIONS = (
    ("NEW", "DRAFT"),
    ("DRAFT", "PENDING_APPROVAL"),
    ("DRAFT", "CANCELLED"),
    ("PENDING_APPROVAL", "APPROVED"),
    ("PENDING_APPROVAL", "DRAFT"),  # rejected or withdrawn
    ("PENDING_APPROVAL", "CANCELLED"),
    ("APPROVED", "PUBLISHED"),
    ("APPROVED", "CANCELLED"),
    ("PUBLISHED", "ON_HOLD"),
    ("PUBLISHED", "CANCELLED"),
    ("PUBLISHED", "ARCHIVED"),
    ("ON_HOLD", "PUBLISHED"),
    ("ON_HOLD", "CANCELLED"),
    ("ON_HOLD", "ARCHIVED"),
)
for _from, _to in JOB_TRANSITIONS:
    JOB_STATUS_CHANGES.labels(_from, _to)
for _outcome in ("delivered", "retry", "failed"):
    OUTBOX_DELIVERIES.labels(_outcome)
for _outcome in ("accepted", "duplicate", "rejected"):
    APPLICATIONS_RECEIVED.labels(_outcome)
for _outcome in ("accepted", "refused"):
    SERVICE_TOKENS.labels(_outcome)


def route_template(scope: Scope) -> str:
    """The matched route's template, set by Starlette's router once a route matches, e.g.
    "/users/{employee_id}" (without the shared API_PREFIX: the API router is mounted under it)."""
    route = scope.get("route")
    return getattr(route, "path", None) or UNMATCHED_ROUTE


def current_trace_exemplar() -> dict[str, str] | None:
    """{"trace_id": ...} of the current (kept) trace, to attach to an observation."""
    span = trace.get_current_span().get_span_context()
    if span.is_valid and span.trace_flags.sampled:
        return {"trace_id": format(span.trace_id, "032x")}
    return None


def observe_request(method: str, route: str, status: int, duration_seconds: float) -> None:
    HTTP_REQUESTS.labels(method, route, str(status)).inc()
    # Exemplar (step 7): the bucket also remembers one recent trace id that landed in it, so
    # a slow point on the latency chart can open an example trace of that slow request.
    HTTP_DURATION.labels(method, route).observe(duration_seconds, exemplar=current_trace_exemplar())


class OutboxCollector(Collector):
    """outbox_events{status=...}: how many events are PENDING, PUBLISHED or FAILED.

    A custom collector runs when Prometheus scrapes, so the number is read fresh from the
    database instead of being kept up to date by hand. A growing PENDING count means the
    dispatcher is stuck; any FAILED needs a look."""

    def collect(self):
        from app.core.database import SessionLocal
        from app.models.events import OutboxEvent, OutboxStatus

        gauge = GaugeMetricFamily("outbox_events", "Outbox events by status.", labels=["status"])
        try:
            with SessionLocal() as db:
                counts = dict(db.execute(select(OutboxEvent.status, func.count()).group_by(OutboxEvent.status)).all())
        except Exception:  # the database being down shouldn't break /metrics
            logger.warning("Could not count outbox events for metrics", exc_info=True)
            return
        for status in OutboxStatus:
            gauge.add_metric([status.value], counts.get(status, 0))
        yield gauge


_outbox_collector: OutboxCollector | None = None


def register_collectors() -> None:
    """Add the collectors that read the database. Called once at start-up (not at import,
    so tests and scripts that import this module don't query anything)."""
    global _outbox_collector
    if _outbox_collector is None:
        _outbox_collector = OutboxCollector()
        REGISTRY.register(_outbox_collector)


def metrics_endpoint(request: Request) -> Response:
    """GET /metrics. Prometheus asks for the OpenMetrics format (Accept header), which is the
    one that includes exemplars; a browser or curl gets the classic text format."""
    encoder, content_type = choose_encoder(request.headers.get("accept"))
    return Response(encoder(REGISTRY), media_type=content_type)
