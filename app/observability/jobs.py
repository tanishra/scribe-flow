"""Trace, log context, and metrics for worker jobs."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from typing import AsyncIterator, Callable

from ..services.logging_service import log_context
from . import metrics
from .tracing import attach_trace_context, get_tracer


@asynccontextmanager
async def job_run(
    kind: str,
    job_id: str,
    status_lookup: Callable[[], str | None],
    trace_context: dict[str, str] | None = None,
) -> AsyncIterator[None]:
    """Run one worker job with trace context, logs, and duration metrics."""
    started = time.perf_counter()
    tracer = get_tracer("authograph.worker")
    metrics.JOBS_IN_PROGRESS.labels(kind=kind).inc()
    status = "unknown"
    with attach_trace_context(trace_context), log_context(job_id=job_id):
        with tracer.start_as_current_span(f"job.{kind}") as current:
            current.set_attribute("job.id", job_id)
            current.set_attribute("job.kind", kind)
            try:
                yield
            except Exception as exc:
                status = "error"
                current.record_exception(exc)
                current.set_attribute("error.kind", metrics.error_kind(exc))
                raise
            finally:
                try:
                    status = status_lookup() or status
                except Exception:
                    pass
                current.set_attribute("job.status", status)
                metrics.JOBS_IN_PROGRESS.labels(kind=kind).dec()
                metrics.record_job(
                    kind,
                    status,
                    time.perf_counter() - started,
                )
                if status in {"queued", "retrying"}:
                    metrics.record_job_retry(kind)
