"""Structured JSON logging, request/job context, and secret/PII redaction."""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import Any, Iterator

from ..settings import get_settings

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")
job_id_ctx: ContextVar[str] = ContextVar("job_id", default="-")
user_id_ctx: ContextVar[str] = ContextVar("user_id", default="-")
route_ctx: ContextVar[str] = ContextVar("route", default="-")
status_ctx: ContextVar[str] = ContextVar("status", default="-")

_CONTEXT_VARS = {
    "request_id": request_id_ctx,
    "job_id": job_id_ctx,
    "user_id": user_id_ctx,
    "route": route_ctx,
    "status": status_ctx,
}

_EXTRA_FIELDS = (
    "event",
    "method",
    "path",
    "route",
    "status",
    "status_code",
    "duration_ms",
    "provider",
    "model",
    "platform",
    "operation",
    "error_kind",
    "attempt",
    "component",
    "queue",
    "worker",
)

_SENSITIVE_KEY_RE = re.compile(
    r"(?i)(password|passwd|secret|token|api[_-]?key|authorization|"
    r"cookie|private[_-]?key|otp|refresh|session)"
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_API_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b")
_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization|otp)\b"
    r"\s*[:=]\s*([^\s,;\"'}]+)"
)
_OTP_CONTEXT_RE = re.compile(
    r"(?i)\b(otp|one[- ]time code|verification code|login code)\b"
    r"([^\d]{0,24})(\d{4,8})"
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_PHONE_RE = re.compile(
    r"(?<![\w-])(?:\+\d{1,3}[\s.-]?)?"
    r"(?:\(\d{2,4}\)[\s.-]?)?\d{3,4}[\s.-]\d{3,4}"
    r"(?:[\s.-]\d{2,4})?(?![\w-])"
)
_IDENTIFIER_KEYS = {"request_id", "job_id", "trace_id", "span_id", "route", "path"}


def redact_text(value: str) -> str:
    """Redact credentials, OTPs, emails, phone numbers, and SSNs from text."""
    if not value:
        return value
    text = _BEARER_RE.sub("Bearer [REDACTED]", value)
    text = _JWT_RE.sub("[REDACTED_JWT]", text)
    text = _API_KEY_RE.sub("[REDACTED_API_KEY]", text)
    text = _ASSIGNMENT_RE.sub(
        lambda match: f"{match.group(1)}=[REDACTED]",
        text,
    )
    text = _OTP_CONTEXT_RE.sub(
        lambda match: f"{match.group(1)}{match.group(2)}[REDACTED_OTP]",
        text,
    )
    text = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = _SSN_RE.sub("[REDACTED_SSN]", text)
    text = _PHONE_RE.sub(_redact_phone, text)
    return text


def _redact_phone(match: re.Match) -> str:
    candidate = match.group(0)
    if sum(character.isdigit() for character in candidate) < 10:
        return candidate
    return "[REDACTED_PHONE]"


def sanitize(value: Any, *, key: str | None = None) -> Any:
    """Recursively redact sensitive keys and values in structured data."""
    if key and _SENSITIVE_KEY_RE.search(key):
        return "[REDACTED]"
    if key in _IDENTIFIER_KEYS and isinstance(value, str):
        return value
    if isinstance(value, dict):
        return {
            str(item_key): sanitize(item_value, key=str(item_key))
            for item_key, item_value in value.items()
        }
    if isinstance(value, (list, tuple, set)):
        return [sanitize(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def set_log_context(**values: Any) -> list[tuple[ContextVar[str], Any]]:
    """Set log context values and return tokens for resetting them."""
    tokens: list[tuple[ContextVar[str], Any]] = []
    for name, value in values.items():
        variable = _CONTEXT_VARS.get(name)
        if variable is None or value is None:
            continue
        tokens.append((variable, variable.set(str(value))))
    return tokens


def reset_log_context(tokens: list[tuple[ContextVar[str], Any]]) -> None:
    for variable, token in reversed(tokens):
        variable.reset(token)


@contextmanager
def log_context(**values: Any) -> Iterator[None]:
    tokens = set_log_context(**values)
    try:
        yield
    finally:
        reset_log_context(tokens)


def current_log_context() -> dict[str, str]:
    context = {name: variable.get() for name, variable in _CONTEXT_VARS.items()}
    return {
        key: value
        for key, value in context.items()
        if value not in {None, "", "-"}
    }


class RequestContextFilter(logging.Filter):
    """Inject request/job context into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get()
        record.job_id = job_id_ctx.get()
        record.user_id = user_id_ctx.get()
        record.route = route_ctx.get()
        record.status = status_ctx.get()
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line, with sensitive fields redacted."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_ctx.get(),
            "job_id": job_id_ctx.get(),
            "user_id": user_id_ctx.get(),
            "route": route_ctx.get(),
            "status": status_ctx.get(),
        }
        for field in _EXTRA_FIELDS:
            if hasattr(record, field):
                payload[field] = getattr(record, field)

        span_context = _span_context()
        if span_context:
            payload["trace_id"], payload["span_id"] = span_context

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        clean = sanitize(payload)
        return json.dumps(clean, default=str, ensure_ascii=True)


class RedactingFormatter(logging.Formatter):
    """Plain-text fallback that still redacts secrets and PII."""

    def format(self, record: logging.LogRecord) -> str:
        return redact_text(super().format(record))


def _span_context() -> tuple[str, str] | None:
    try:
        from opentelemetry import trace

        context = trace.get_current_span().get_span_context()
        if not context.is_valid:
            return None
        return f"{context.trace_id:032x}", f"{context.span_id:016x}"
    except Exception:  # pragma: no cover - tracing is optional at runtime
        return None


def setup_logger(name: str = "blog_writer_ai") -> logging.Logger:
    logger = logging.getLogger(name)
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logger.setLevel(level)
    logger.propagate = False

    if logger.hasHandlers():
        return logger

    if settings.log_json:
        formatter: logging.Formatter = JsonFormatter()
    else:
        formatter = RedactingFormatter(
            "%(asctime)s - %(name)s - %(levelname)s - "
            "[request_id=%(request_id)s] - [job_id=%(job_id)s] - "
            "[user_id=%(user_id)s] - %(message)s"
        )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(RequestContextFilter())
    logger.addHandler(console_handler)

    if settings.log_file_enabled:
        log_dir = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "logs",
        )
        os.makedirs(log_dir, exist_ok=True)
        file_handler = RotatingFileHandler(
            os.path.join(log_dir, "app.log"),
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        file_handler.addFilter(RequestContextFilter())
        logger.addHandler(file_handler)

    return logger


logger = setup_logger()
