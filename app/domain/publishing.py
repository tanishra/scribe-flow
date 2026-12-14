"""Publishing domain helpers."""

from __future__ import annotations

import hashlib

STATUSES = {
    "pending",
    "publishing",
    "published",
    "retrying",
    "scheduled",
    "failed",
    "dead_letter",
}


def content_version(content: str) -> str:
    return hashlib.sha256((content or "").encode("utf-8")).hexdigest()[:16]


def idempotency_key(job_id: str, platform: str, version: str) -> str:
    return f"publish:{job_id}:{platform}:{version}"


def retry_delay(attempts: int, base: float, maximum: float) -> float:
    exponent = max(0, attempts - 1)
    return min(base * (2**exponent), maximum)
