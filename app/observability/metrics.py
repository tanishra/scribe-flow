"""Prometheus metrics shared by the API and worker."""

from __future__ import annotations

import os

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    multiprocess,
)

_NAMESPACE = "authograph"

HTTP_REQUESTS = Counter(
    "http_requests",
    "HTTP requests by method, route, and status.",
    ["method", "route", "status"],
    namespace=_NAMESPACE,
)
HTTP_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration.",
    ["method", "route"],
    namespace=_NAMESPACE,
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)

JOBS = Counter(
    "jobs",
    "Generation jobs by terminal state.",
    ["kind", "status"],
    namespace=_NAMESPACE,
)
JOB_DURATION = Histogram(
    "job_duration_seconds",
    "Generation job duration.",
    ["kind", "status"],
    namespace=_NAMESPACE,
    buckets=(5, 15, 30, 60, 120, 300, 600, 900, 1800, 3600),
)
JOB_RETRIES = Counter(
    "job_retries",
    "Generation job retries.",
    ["kind"],
    namespace=_NAMESPACE,
)
JOBS_IN_PROGRESS = Gauge(
    "jobs_in_progress",
    "Generation or publication jobs currently running.",
    ["kind"],
    namespace=_NAMESPACE,
    multiprocess_mode="livesum",
)
QUEUE_DEPTH = Gauge(
    "queue_depth",
    "Jobs waiting in the Arq queue.",
    namespace=_NAMESPACE,
    multiprocess_mode="max",
)
QUEUE_OLDEST_AGE = Gauge(
    "queue_oldest_age_seconds",
    "Age of the oldest queued job.",
    namespace=_NAMESPACE,
    multiprocess_mode="max",
)

LLM_REQUESTS = Counter(
    "llm_requests",
    "LLM requests by provider, model, and operation.",
    ["provider", "model", "operation"],
    namespace=_NAMESPACE,
)
LLM_ERRORS = Counter(
    "llm_errors",
    "LLM errors by provider and bounded error kind.",
    ["provider", "error_kind"],
    namespace=_NAMESPACE,
)
LLM_LATENCY = Histogram(
    "llm_latency_seconds",
    "LLM request latency.",
    ["provider", "model"],
    namespace=_NAMESPACE,
    buckets=(0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60),
)

IMAGE_GENERATIONS = Counter(
    "image_generations",
    "Image generation attempts by status.",
    ["provider", "status"],
    namespace=_NAMESPACE,
)

PUBLICATIONS = Counter(
    "publications",
    "Publication attempts by platform and status.",
    ["platform", "status"],
    namespace=_NAMESPACE,
)
PUBLISH_FAILURES = Counter(
    "publish_failures",
    "Publishing failures by platform and error kind.",
    ["platform", "error_kind"],
    namespace=_NAMESPACE,
)
PUBLISH_DURATION = Histogram(
    "publish_duration_seconds",
    "Publishing duration by platform and status.",
    ["platform", "status"],
    namespace=_NAMESPACE,
    buckets=(0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60),
)

PAYMENT_MISMATCHES = Counter(
    "payment_mismatches",
    "Credit/payment reconciliation mismatches.",
    namespace=_NAMESPACE,
)
PAYMENT_MISMATCHES_CURRENT = Gauge(
    "payment_mismatches_current",
    "Most recent reconciliation mismatch count.",
    namespace=_NAMESPACE,
    multiprocess_mode="max",
)
COST_USD = Counter(
    "usage_cost_usd",
    "Estimated provider cost in USD.",
    ["provider", "model", "operation"],
    namespace=_NAMESPACE,
)
TOKENS = Counter(
    "usage_tokens",
    "Provider tokens by direction.",
    ["provider", "model", "direction"],
    namespace=_NAMESPACE,
)

STORAGE_ERRORS = Counter(
    "storage_errors",
    "Object storage errors by operation.",
    ["operation"],
    namespace=_NAMESPACE,
)

SSE_STREAMS = Counter(
    "sse_streams",
    "SSE stream lifecycle events.",
    ["event"],
    namespace=_NAMESPACE,
)


def observe_http(
    method: str,
    route: str,
    status: int,
    duration_seconds: float,
) -> None:
    HTTP_REQUESTS.labels(
        method=method.upper()[:12],
        route=route[:200],
        status=str(status),
    ).inc()
    HTTP_DURATION.labels(method=method.upper()[:12], route=route[:200]).observe(
        max(0.0, duration_seconds)
    )


def record_job(kind: str, status: str, duration_seconds: float) -> None:
    JOBS.labels(kind=kind, status=status).inc()
    JOB_DURATION.labels(kind=kind, status=status).observe(
        max(0.0, duration_seconds)
    )


def record_job_retry(kind: str) -> None:
    JOB_RETRIES.labels(kind=kind).inc()


def set_queue_stats(depth: int, oldest_age_seconds: float) -> None:
    QUEUE_DEPTH.set(max(0, depth))
    QUEUE_OLDEST_AGE.set(max(0.0, oldest_age_seconds))


def record_llm_request(provider: str, model: str, operation: str) -> None:
    LLM_REQUESTS.labels(
        provider=provider,
        model=model[:80],
        operation=operation,
    ).inc()


def record_llm_error(provider: str, error_kind: str) -> None:
    LLM_ERRORS.labels(provider=provider, error_kind=error_kind).inc()


def observe_llm_latency(provider: str, model: str, seconds: float) -> None:
    LLM_LATENCY.labels(provider=provider, model=model[:80]).observe(
        max(0.0, seconds)
    )


def record_image_generation(provider: str, status: str) -> None:
    IMAGE_GENERATIONS.labels(provider=provider, status=status).inc()


def record_publication(
    platform: str,
    status: str,
    duration_seconds: float,
) -> None:
    PUBLICATIONS.labels(platform=platform, status=status).inc()
    PUBLISH_DURATION.labels(platform=platform, status=status).observe(
        max(0.0, duration_seconds)
    )


def record_publish_failure(platform: str, error_kind: str) -> None:
    PUBLISH_FAILURES.labels(
        platform=platform,
        error_kind=error_kind,
    ).inc()


def record_payment_mismatches(count: int) -> None:
    if count > 0:
        PAYMENT_MISMATCHES.inc(count)
    PAYMENT_MISMATCHES_CURRENT.set(max(0, count))


def record_usage_cost(
    provider: str,
    model: str,
    operation: str,
    amount_usd: float,
    *,
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> None:
    if amount_usd > 0:
        COST_USD.labels(
            provider=provider,
            model=model[:80],
            operation=operation,
        ).inc(amount_usd)
    if input_tokens:
        TOKENS.labels(
            provider=provider,
            model=model[:80],
            direction="input",
        ).inc(input_tokens)
    if output_tokens:
        TOKENS.labels(
            provider=provider,
            model=model[:80],
            direction="output",
        ).inc(output_tokens)


def record_storage_error(operation: str) -> None:
    STORAGE_ERRORS.labels(operation=operation[:60]).inc()


def record_sse(event: str) -> None:
    SSE_STREAMS.labels(event=event[:40]).inc()


def error_kind(exc: BaseException) -> str:
    """Map provider exceptions to a bounded Prometheus label."""
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(exc, "http_status", None)
    text = str(exc).lower()
    if status == 429 or "429" in text or "rate limit" in text:
        return "429"
    if status in {401, 403} or "unauthorized" in text or "api key" in text:
        return "auth"
    if "timeout" in text or "timed out" in text:
        return "timeout"
    if status and 500 <= int(status) < 600:
        return "5xx"
    return type(exc).__name__[:60]


def render_metrics() -> bytes:
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        return generate_latest(registry)
    return generate_latest()


__all__ = ["CONTENT_TYPE_LATEST", "render_metrics"]
