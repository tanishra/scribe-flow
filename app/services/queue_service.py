"""Arq/Redis queue adapter used by the API and the reaper."""

from __future__ import annotations

import asyncio
from typing import Optional
from uuid import uuid4

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from ..observability.tracing import trace_headers
from ..settings import get_settings
from .logging_service import logger

settings = get_settings()

_pool: Optional[ArqRedis] = None
_pool_lock = asyncio.Lock()


class QueueUnavailable(RuntimeError):
    """Raised when Redis cannot accept or serve jobs."""


def _settings() -> RedisSettings:
    if not settings.redis_url:
        raise QueueUnavailable("REDIS_URL is not configured.")
    return RedisSettings.from_dsn(settings.redis_url)


async def get_pool() -> ArqRedis:
    global _pool
    if _pool is not None:
        return _pool

    async with _pool_lock:
        if _pool is None:
            if not settings.redis_url:
                raise QueueUnavailable("REDIS_URL is not configured.")
            try:
                _pool = await create_pool(
                    _settings(),
                    default_queue_name=settings.job_queue_name,
                )
            except Exception as exc:
                raise QueueUnavailable("The job queue is unavailable.") from exc
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        try:
            await _pool.aclose()
        finally:
            _pool = None


async def enqueue_generation_job(
    job_id: str,
    attempt: int = 0,
    defer_seconds: float | None = None,
) -> bool:
    """Enqueue one logical job attempt. Returns False for a duplicate."""
    try:
        pool = await get_pool()
        job = await pool.enqueue_job(
            "generate_blog_job",
            job_id,
            trace_headers(),
            _job_id=f"{job_id}:{attempt}",
            _defer_by=defer_seconds,
        )
    except QueueUnavailable:
        raise
    except Exception as exc:
        logger.error("Failed to enqueue job %s: %s", job_id, exc)
        await close_pool()
        raise QueueUnavailable("The job queue is unavailable.") from exc
    return job is not None


async def enqueue_recovery_job(
    job_id: str,
    defer_seconds: float | None = None,
) -> bool:
    """Re-enqueue a stuck job under a fresh Arq id.

    A previous attempt can leave an Arq result key behind for an hour. A fresh
    id guarantees recovery is not blocked by that key; the database claim in
    ``mark_running`` still prevents two workers from running the job.
    """
    try:
        pool = await get_pool()
        job = await pool.enqueue_job(
            "generate_blog_job",
            job_id,
            trace_headers(),
            _job_id=f"{job_id}:r{uuid4().hex}",
            _defer_by=defer_seconds,
        )
    except QueueUnavailable:
        raise
    except Exception as exc:
        logger.error("Failed to recover job %s: %s", job_id, exc)
        await close_pool()
        raise QueueUnavailable("The job queue is unavailable.") from exc
    return job is not None


async def enqueue_publication_job(
    publication_id: int,
    defer_seconds: float | None = None,
    *,
    suffix: str = "",
) -> bool:
    """Enqueue one publication attempt with a unique or deterministic id."""
    try:
        pool = await get_pool()
        job = await pool.enqueue_job(
            "publish_publication_job",
            publication_id,
            trace_headers(),
            _job_id=f"publish:{publication_id}:{suffix or uuid4().hex}",
            _defer_by=defer_seconds,
        )
    except QueueUnavailable:
        raise
    except Exception as exc:
        logger.error(
            "Failed to enqueue publication %s: %s",
            publication_id,
            exc,
        )
        await close_pool()
        raise QueueUnavailable("The job queue is unavailable.") from exc
    return job is not None


async def queue_stats() -> tuple[int, float]:
    """Return (depth, oldest age seconds) for the Arq queue."""
    import time

    pool = await get_pool()
    depth = int(await pool.zcard(settings.job_queue_name))
    rows = await pool.zrange(
        settings.job_queue_name,
        0,
        0,
        withscores=True,
    )
    if not rows:
        return depth, 0.0
    oldest_ms = float(rows[0][1])
    return depth, max(0.0, time.time() - oldest_ms / 1000)


async def queue_ready() -> bool:
    global _pool
    try:
        pool = await get_pool()
        ready = bool(await pool.ping())
        if not ready:
            await close_pool()
        return ready
    except Exception as exc:
        logger.warning("Queue readiness check failed: %s", exc)
        await close_pool()
        return False
