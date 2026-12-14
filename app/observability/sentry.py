"""Optional Sentry error reporting with PII scrubbing."""

from __future__ import annotations

from typing import Any

from ..services.logging_service import current_log_context, redact_text, sanitize
from ..settings import get_settings

_initialized = False


def _scrub_breadcrumb(breadcrumb: dict[str, Any], _hint: dict) -> dict[str, Any]:
    return sanitize(breadcrumb)


def _scrub_event(event: dict[str, Any], _hint: dict) -> dict[str, Any]:
    event = sanitize(event)
    request = event.get("request")
    if isinstance(request, dict):
        request.pop("data", None)
        request.pop("cookies", None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = sanitize(headers)
    context = current_log_context()
    tags = event.setdefault("tags", {})
    for key in ("request_id", "job_id", "user_id"):
        if key in context:
            tags[key] = context[key]
    return event


def init_sentry(service_name: str) -> bool:
    """Initialize Sentry only when a DSN is configured."""
    global _initialized
    if _initialized:
        return True
    settings = get_settings()
    if not settings.sentry_dsn:
        return False

    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.environment,
        release=settings.app_version,
        send_default_pii=False,
        max_request_body_size="never",
        traces_sample_rate=settings.sentry_traces_sample_rate,
        profiles_sample_rate=0.0,
        integrations=[FastApiIntegration(), SqlalchemyIntegration()],
        before_send=_scrub_event,
        before_breadcrumb=_scrub_breadcrumb,
    )
    sentry_sdk.set_tag("service", service_name)
    _initialized = True
    return True


def capture_exception(exc: BaseException) -> None:
    if not _initialized:
        return
    try:
        import sentry_sdk

        sentry_sdk.capture_exception(exc)
    except Exception:
        pass


def set_context(**values: Any) -> None:
    if not _initialized:
        return
    try:
        import sentry_sdk

        for key, value in values.items():
            if value is not None:
                sentry_sdk.set_tag(key, redact_text(str(value)))
    except Exception:
        pass
