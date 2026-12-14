"""OpenTelemetry tracing and queue trace-context propagation."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from opentelemetry import context as otel_context
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from ..settings import get_settings
from .metrics import error_kind

_propagator = TraceContextTextMapPropagator()
_configured = False
_enabled = False
_provider: TracerProvider | None = None


def _parse_headers(raw: str | None) -> dict[str, str]:
    headers: dict[str, str] = {}
    for item in (raw or "").split(","):
        if "=" not in item:
            continue
        key, value = item.split("=", 1)
        if key.strip():
            headers[key.strip()] = value.strip()
    return headers


def _traces_endpoint(endpoint: str) -> str:
    base = endpoint.rstrip("/")
    return base if base.endswith("/v1/traces") else f"{base}/v1/traces"


def setup_tracing(service_name: str) -> bool:
    """Configure an OTLP exporter when an endpoint is configured."""
    global _configured, _enabled, _provider
    if _configured:
        return _enabled
    _configured = True

    settings = get_settings()
    if not settings.otel_exporter_otlp_endpoint:
        return False

    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.instrumentation.botocore import BotocoreInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.instrumentation.redis import RedisInstrumentor

        resource = Resource.create(
            {
                "service.name": service_name,
                "service.version": settings.app_version,
                "deployment.environment": settings.environment,
            }
        )
        provider = TracerProvider(
            resource=resource,
            sampler=ParentBased(
                root=TraceIdRatioBased(settings.otel_traces_sample_ratio)
            ),
        )
        provider.add_span_processor(
            BatchSpanProcessor(
                OTLPSpanExporter(
                    endpoint=_traces_endpoint(
                        settings.otel_exporter_otlp_endpoint
                    ),
                    headers=_parse_headers(
                        settings.otel_exporter_otlp_headers
                    ),
                    timeout=10,
                )
            )
        )
        trace.set_tracer_provider(provider)
        HTTPXClientInstrumentor().instrument()
        RedisInstrumentor().instrument()
        BotocoreInstrumentor().instrument()
        _provider = provider
        _enabled = True
    except Exception:
        from ..services.logging_service import logger

        logger.exception("OpenTelemetry setup failed; continuing without traces.")
        _enabled = False
    return _enabled


def instrument_app(app: Any) -> None:
    if not _enabled:
        return
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(
            app,
            excluded_urls="healthz,readyz,metrics",
        )
    except Exception:
        from ..services.logging_service import logger

        logger.exception("FastAPI tracing instrumentation failed.")


def instrument_database(engine: Any) -> None:
    if not _enabled:
        return
    try:
        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

        SQLAlchemyInstrumentor().instrument(engine=engine)
    except Exception:
        from ..services.logging_service import logger

        logger.exception("SQLAlchemy tracing instrumentation failed.")


def trace_headers() -> dict[str, str]:
    """Return W3C trace context headers for a queued job."""
    carrier: dict[str, str] = {}
    try:
        _propagator.inject(carrier)
    except Exception:
        return {}
    return carrier


@contextmanager
def attach_trace_context(carrier: dict[str, str] | None) -> Iterator[None]:
    """Attach a parent trace context extracted from queue metadata."""
    if not carrier:
        yield
        return
    try:
        context = _propagator.extract(carrier)
        token = otel_context.attach(context)
    except Exception:
        yield
        return
    try:
        yield
    finally:
        otel_context.detach(token)


def get_tracer(name: str = "authograph") -> trace.Tracer:
    return trace.get_tracer(name)


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[Any]:
    with get_tracer().start_as_current_span(name) as current:
        for key, value in attributes.items():
            if value is not None:
                current.set_attribute(key, str(value))
        try:
            yield current
        except Exception as exc:
            current.record_exception(exc)
            current.set_attribute("error.kind", error_kind(exc))
            raise


def shutdown_tracing() -> None:
    global _provider
    if _provider is not None:
        try:
            _provider.shutdown()
        except Exception:
            pass
        _provider = None
