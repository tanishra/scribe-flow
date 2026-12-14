"""Observability setup shared by the API and workers."""

from __future__ import annotations

from .metrics import render_metrics
from .sentry import capture_exception, init_sentry
from .tracing import (
    attach_trace_context,
    instrument_app,
    instrument_database,
    setup_tracing,
    shutdown_tracing,
    span,
    trace_headers,
)


def setup_observability(service_name: str) -> bool:
    """Initialize Sentry and tracing without failing application startup."""
    init_sentry(service_name)
    return setup_tracing(service_name)


__all__ = [
    "attach_trace_context",
    "capture_exception",
    "init_sentry",
    "instrument_app",
    "instrument_database",
    "render_metrics",
    "setup_observability",
    "setup_tracing",
    "shutdown_tracing",
    "span",
    "trace_headers",
]
