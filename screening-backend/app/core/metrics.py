"""Prometheus metrics: numbers the app keeps in memory and shows at GET /metrics.

Prometheus reads (scrapes) /metrics every 15 s and stores each value with a timestamp,
so it can draw graphs and answer "how many / how fast" over time.

The three kinds used here:
- Counter   only goes up (requests served, mails received). Graphs use its rate:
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
JWKS_FETCHES = Counter(
    "jwks_fetches_total",
    "Fetches of Recruitment's public token keys (JWKS): ok or failed (the cached keys stay in use).",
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
# ---------- Screening ----------

SCREENINGS = Counter(
    "screening_runs_total",  # not "screenings_total": that would also claim "screenings", the gauge below
    "Screenings finished or put off: done, unreadable (no text in the PDF), no_criteria (the job "
    "has none), failed (gave up), retry (will try again).",
    ["outcome"],
)
SCREENING_SUGGESTIONS = Counter(
    "screening_suggestions_total",
    "Scored CVs by suggestion: pass, below, or none (the job has no pass mark).",
    ["suggestion"],
)
CV_READER_SECONDS = Histogram(
    "cv_reader_seconds",
    "Time the AI model took to read one CV.",
    buckets=(0.5, 1, 2, 5, 10, 20, 30, 60, 120),
)
CV_READER_ERRORS = Counter(
    "cv_reader_errors_total",
    "Failed calls to the AI model: rate_limited (429), unavailable (5xx, network), bad_answer "
    "(not the expected JSON), refused (e.g. bad key).",
    ["kind"],
)

# ---------- Call analyses ----------

CALL_ANALYSES = Counter(
    "call_analysis_runs_total",  # not "call_analyses_total": that would also claim the gauge "call_analyses"
    "Call analyses finished or put off: done, no_transcript (the candidate said nothing), "
    "no_criteria, failed (gave up), retry (will try again).",
    ["outcome"],
)
TRANSCRIPT_READER_SECONDS = Histogram(
    "transcript_reader_seconds",
    "Time the AI model took to read one call transcript.",
    buckets=(0.5, 1, 2, 5, 10, 20, 30, 60, 120),
)
TRANSCRIPT_READER_ERRORS = Counter(
    "transcript_reader_errors_total",
    "Failed calls to the AI model for a transcript: rate_limited, unavailable, bad_answer, refused.",
    ["kind"],
)

for _outcome in ("ok", "failed"):
    JWKS_FETCHES.labels(_outcome)
for _outcome in ("delivered", "retry", "failed"):
    OUTBOX_DELIVERIES.labels(_outcome)
for _outcome in ("done", "unreadable", "no_criteria", "failed", "retry"):
    SCREENINGS.labels(_outcome)
for _suggestion in ("pass", "below", "none"):
    SCREENING_SUGGESTIONS.labels(_suggestion)
for _kind in ("rate_limited", "unavailable", "bad_answer", "refused"):
    CV_READER_ERRORS.labels(_kind)
    TRANSCRIPT_READER_ERRORS.labels(_kind)
for _outcome in ("done", "no_transcript", "no_criteria", "failed", "retry"):
    CALL_ANALYSES.labels(_outcome)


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


class ScreeningCollector(Collector):
    """screenings{status=...}: how many screenings are PENDING, DONE, UNREADABLE, NO_CRITERIA or
    FAILED, read fresh at each scrape. A PENDING count that keeps growing means the screener is
    stuck or out of quota."""

    def collect(self):
        from app.core.database import SessionLocal
        from app.models.screening import Screening, ScreeningStatus

        gauge = GaugeMetricFamily("screenings", "Screenings by status.", labels=["status"])
        try:
            with SessionLocal() as db:
                counts = dict(db.execute(select(Screening.status, func.count()).group_by(Screening.status)).all())
        except Exception:
            logger.warning("Could not count screenings for metrics", exc_info=True)
            return
        for status in ScreeningStatus:
            gauge.add_metric([status.value], counts.get(status, 0))
        yield gauge


class CallAnalysisCollector(Collector):
    """call_analyses{status=...}, read fresh at each scrape."""

    def collect(self):
        from app.core.database import SessionLocal
        from app.models.call_analysis import CallAnalysis, CallAnalysisStatus

        gauge = GaugeMetricFamily("call_analyses", "Call analyses by status.", labels=["status"])
        try:
            with SessionLocal() as db:
                counts = dict(db.execute(select(CallAnalysis.status, func.count()).group_by(CallAnalysis.status)).all())
        except Exception:
            logger.warning("Could not count call analyses for metrics", exc_info=True)
            return
        for status in CallAnalysisStatus:
            gauge.add_metric([status.value], counts.get(status, 0))
        yield gauge


_collectors: list[Collector] = []


def register_collectors() -> None:
    """Add the collectors that read the database. Called once at start-up (not at import,
    so tests and scripts that import this module don't query anything)."""
    if not _collectors:
        _collectors.extend([OutboxCollector(), ScreeningCollector(), CallAnalysisCollector()])
        for collector in _collectors:
            REGISTRY.register(collector)


def metrics_endpoint(request: Request) -> Response:
    """GET /metrics. Prometheus asks for the OpenMetrics format (Accept header), which is the
    one that includes exemplars; a browser or curl gets the classic text format."""
    encoder, content_type = choose_encoder(request.headers.get("accept"))
    return Response(encoder(REGISTRY), media_type=content_type)
