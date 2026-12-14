import json
import logging

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from app.observability import metrics
from app.observability.sentry import _scrub_event
from app.observability.tracing import get_tracer, trace_headers
from app.services.logging_service import (
    JsonFormatter,
    log_context,
    redact_text,
    sanitize,
)


def test_redact_text_covers_credentials_otp_and_pii() -> None:
    raw = (
        "Authorization: Bearer abc.def.ghi "
        "api_key=sk-live-secret "
        "otp 482913 "
        "email user@example.com "
        "phone +1 415 555 0100 "
        "ssn 123-45-6789"
    )
    cleaned = redact_text(raw)
    assert "abc.def.ghi" not in cleaned
    assert "sk-live-secret" not in cleaned
    assert "482913" not in cleaned
    assert "user@example.com" not in cleaned
    assert "415 555 0100" not in cleaned
    assert "123-45-6789" not in cleaned


def test_sanitize_redacts_nested_sensitive_keys() -> None:
    value = {
        "headers": {"Authorization": "Bearer secret"},
        "password": "hunter2",
        "nested": [{"refresh_token": "refresh"}],
    }
    cleaned = sanitize(value)
    assert cleaned["headers"]["Authorization"] == "[REDACTED]"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"][0]["refresh_token"] == "[REDACTED]"


def test_json_formatter_includes_context_and_redacts() -> None:
    record = logging.LogRecord(
        "test",
        logging.INFO,
        __file__,
        1,
        "OTP email sent to user@example.com token=secret",
        (),
        None,
    )
    with log_context(request_id="req-1", job_id="job-1", user_id="7"):
        payload = json.loads(JsonFormatter().format(record))
    assert payload["request_id"] == "req-1"
    assert payload["job_id"] == "job-1"
    assert payload["user_id"] == "7"
    assert "user@example.com" not in payload["message"]
    assert "token=secret" not in payload["message"]


def test_trace_headers_create_w3c_context() -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    with get_tracer().start_as_current_span("queue.publish"):
        headers = trace_headers()

    assert headers["traceparent"].startswith("00-")
    assert len(exporter.get_finished_spans()) == 1


def test_metrics_rendering_contains_core_series() -> None:
    metrics.observe_http("GET", "/healthz", 200, 0.01)
    metrics.record_job("generation", "succeeded", 1.5)
    metrics.record_llm_error("openai", "429")
    body = metrics.render_metrics().decode()
    assert "authograph_http_requests_total" in body
    assert "authograph_job_duration_seconds" in body
    assert "authograph_llm_errors_total" in body


def test_metrics_endpoint_returns_prometheus_text(client) -> None:
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "authograph" in response.text


def test_metrics_endpoint_enforces_optional_token(client, monkeypatch) -> None:
    from app.observability import router as metrics_router

    monkeypatch.setattr(metrics_router.settings, "metrics_token", "scrape-secret")

    denied = client.get("/metrics")
    assert denied.status_code == 403
    allowed = client.get(
        "/metrics",
        headers={"Authorization": "Bearer scrape-secret"},
    )
    assert allowed.status_code == 200


def test_sentry_event_scrubbing_removes_request_body_and_secrets() -> None:
    event = {
        "message": "failed for user@example.com token=abc",
        "request": {
            "data": {"password": "hunter2"},
            "cookies": {"ag_access": "secret"},
            "headers": {"Authorization": "Bearer abc"},
        },
        "extra": {"api_key": "secret"},
    }
    cleaned = _scrub_event(event, {})
    assert "data" not in cleaned["request"]
    assert "cookies" not in cleaned["request"]
    assert "abc" not in cleaned["message"]
    assert cleaned["request"]["headers"]["Authorization"] == "[REDACTED]"
    assert cleaned["extra"]["api_key"] == "[REDACTED]"


@pytest.mark.parametrize(
    ("status", "text", "expected"),
    [
        (429, "rate limit", "429"),
        (401, "unauthorized", "auth"),
        (503, "upstream", "5xx"),
        (None, "request timed out", "timeout"),
    ],
)
def test_error_kind_is_bounded(status, text, expected) -> None:
    exc = RuntimeError(text)
    if status is not None:
        exc.status_code = status
    assert metrics.error_kind(exc) == expected


@pytest.mark.asyncio
async def test_job_run_records_terminal_status_and_gauge() -> None:
    from app.observability.jobs import job_run

    before = metrics.JOBS.labels(kind="unit", status="succeeded")._value.get()
    async with job_run("unit", "job-unit", lambda: "succeeded"):
        assert metrics.JOBS_IN_PROGRESS.labels(kind="unit")._value.get() == 1
    after = metrics.JOBS.labels(kind="unit", status="succeeded")._value.get()
    assert after == before + 1
    assert metrics.JOBS_IN_PROGRESS.labels(kind="unit")._value.get() == 0


def test_uuid_request_ids_are_not_treated_as_phone_numbers() -> None:
    request_id = "52bc1088-5af1-4aa2-9d5d-20514d5d2051"
    assert redact_text(request_id) == request_id
    cleaned = sanitize({"request_id": request_id, "path": f"/jobs/{request_id}"})
    assert cleaned["request_id"] == request_id
    assert cleaned["path"] == f"/jobs/{request_id}"


def test_sentry_initialization_is_opt_in_and_private(monkeypatch) -> None:
    import sentry_sdk

    from app.observability import sentry as sentry_module

    monkeypatch.setattr(sentry_module, "_initialized", False)
    monkeypatch.setattr(sentry_module.get_settings(), "sentry_dsn", None)
    assert sentry_module.init_sentry("test") is False

    captured: dict = {}

    def fake_init(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(sentry_sdk, "init", fake_init)
    monkeypatch.setattr(
        sentry_module.get_settings(),
        "sentry_dsn",
        "https://public@example.com/1",
    )
    try:
        assert sentry_module.init_sentry("test") is True
    finally:
        sentry_module._initialized = False

    assert captured["send_default_pii"] is False
    assert captured["max_request_body_size"] == "never"
    assert captured["before_send"] is _scrub_event
