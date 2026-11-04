"""Prometheus metrics: /metrics, the HTTP metrics (labelled by route template) and the business metrics."""

from prometheus_client import REGISTRY

from tests.job_helpers import approve, job_fields, make_job, submit, world  # noqa: F401  (fixture)


def sample(name, **labels):
    return REGISTRY.get_sample_value(name, labels) or 0


def test_metrics_page_needs_no_token_and_is_not_counted(client):
    before = sample("http_requests_total", method="GET", route="/metrics", status_code="200")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "http_requests_total" in response.text
    assert "outbox_events" in response.text  # read from the database at scrape time
    assert sample("http_requests_total", method="GET", route="/metrics", status_code="200") == before
    assert "X-Request-ID" not in response.headers


def test_requests_are_counted_by_route_template(client, admin_headers):
    route = "/users/{employee_id}"  # the template, without the shared /api/v1 prefix
    labels = dict(method="GET", route=route, status_code="404")
    count_before = sample("http_requests_total", **labels)
    duration_before = sample("http_request_duration_seconds_count", method="GET", route=route)

    assert client.get("/api/v1/users/NOBODY-1", headers=admin_headers).status_code == 404
    assert client.get("/api/v1/users/NOBODY-2", headers=admin_headers).status_code == 404

    # Two different ids, one series: the label is the template, not the real path.
    assert sample("http_requests_total", **labels) == count_before + 2
    assert sample("http_request_duration_seconds_count", method="GET", route=route) == duration_before + 2
    assert sample("http_requests_in_progress", method="GET") == 0


def test_unknown_paths_share_one_label(client):
    before = sample("http_requests_total", method="GET", route="unmatched", status_code="401")
    client.get("/no/such/path/123")
    client.get("/no/such/path/456")
    assert sample("http_requests_total", method="GET", route="unmatched", status_code="401") == before + 2


def test_job_status_changes_and_outbox_deliveries_are_counted(world):  # noqa: F811
    created = sample("job_status_changes_total", from_status="NEW", to_status="DRAFT")
    submitted = sample("job_status_changes_total", from_status="DRAFT", to_status="PENDING_APPROVAL")
    delivered = sample("outbox_deliveries_total", outcome="delivered")

    job = make_job(world)
    submit(world, job)
    approve(world, job)  # delivers the outbox events

    assert sample("job_status_changes_total", from_status="NEW", to_status="DRAFT") == created + 1
    assert sample("job_status_changes_total", from_status="DRAFT", to_status="PENDING_APPROVAL") == submitted + 1
    assert sample("outbox_deliveries_total", outcome="delivered") > delivered


def test_known_series_exist_from_the_start():
    # Present (at 0 or more) before anything happens, so rate()/increase() see the first event.
    assert REGISTRY.get_sample_value("job_status_changes_total", {"from_status": "APPROVED", "to_status": "PUBLISHED"}) is not None
    assert REGISTRY.get_sample_value("outbox_deliveries_total", {"outcome": "failed"}) is not None
