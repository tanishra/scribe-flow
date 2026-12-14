"""Arq worker that owns generation jobs."""

from __future__ import annotations

import asyncio
import contextlib
import os
import socket

from arq import Retry, cron
from arq.connections import RedisSettings

from app.container import get_container
from app.database import create_db_and_tables, engine, get_session
from app.domain.jobs import JobStatus
from app.observability import (
    capture_exception,
    instrument_database,
    setup_observability,
    shutdown_tracing,
)
from app.observability.jobs import job_run
from app.observability.sentry import set_context
from app.services import generation_service, job_service
from app.services.logging_service import logger
from app.settings import get_settings
from app.utils.time import utcnow
from workers.publishing_worker import (
    publish_publication_job,
    publish_scheduled_job,
    refresh_linkedin_tokens_job,
)
from workers.reaper import (
    audit_assets_job,
    prune_expired_otps_job,
    prune_job_events,
    reap_jobs,
    reconcile_credits_job,
)

settings = get_settings()
worker_id = f"{socket.gethostname()}:{os.getpid()}"


def _cancelled(job_id: str) -> bool:
    with next(get_session()) as session:
        return job_service.is_cancelled(session, job_id)


async def _publish(job_id: str, event_type: str, payload: dict) -> None:
    try:
        await get_container().events.publish(job_id, event_type, payload)
    except Exception as exc:
        logger.error(
            "Could not publish %s event for job %s: %s",
            event_type,
            job_id,
            exc,
        )


async def _heartbeat_loop(
    job_id: str,
    active_worker_id: str,
    stop: asyncio.Event,
    main_task: asyncio.Task,
) -> None:
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=settings.job_heartbeat_seconds)
            return
        except asyncio.TimeoutError:
            pass

        with next(get_session()) as session:
            state = job_service.heartbeat(session, job_id, active_worker_id)
            if state == JobStatus.TIMED_OUT.value:
                job_service.mark_timed_out(session, job_id)
                await _publish(
                    job_id,
                    "job_failed",
                    {
                        "status": "timed_out",
                        "error": f"Generation timed out after {settings.job_timeout_seconds} seconds.",
                    },
                )
                main_task.cancel()
                return
            if state != JobStatus.RUNNING.value:
                main_task.cancel()
                return


def _generation_status(job_id: str) -> str | None:
    with next(get_session()) as session:
        job = job_service.get_job(session, job_id)
        return job.status if job else None


async def generate_blog_job(
    _ctx,
    job_id: str,
    trace_headers: dict[str, str] | None = None,
) -> None:
    """Consume one durable generation job."""
    async with job_run(
        "generation",
        job_id,
        lambda: _generation_status(job_id),
        trace_headers,
    ):
        await _generate_blog_job(_ctx, job_id)


async def _generate_blog_job(_ctx, job_id: str) -> None:
    with next(get_session()) as session:
        job = job_service.mark_running(session, job_id, worker_id)
    if not job:
        logger.info("Job %s is no longer queued; worker skipping.", job_id)
        return

    await _publish(
        job_id,
        "job_started",
        {
            "attempt": job.attempts,
            "topic": job.topic,
            "tone": job.tone,
            "message": "Generation worker started the job.",
        },
    )

    stop_heartbeat = asyncio.Event()
    main_task = asyncio.current_task()
    if main_task is None:  # pragma: no cover - always present inside Arq
        return
    heartbeat_task = asyncio.create_task(
        _heartbeat_loop(job_id, worker_id, stop_heartbeat, main_task)
    )

    try:
        output = await generation_service.execute_generation(
            job_id,
            job.topic,
            job.tone,
            job.user_id,
            should_cancel=lambda: _cancelled(job_id),
            resume=job.attempts > 1,
        )

        with next(get_session()) as session:
            current = job_service.get_job(session, job_id)
            if not current or current.status != JobStatus.RUNNING.value:
                if current and current.status == JobStatus.CANCELLED.value:
                    job_service.cancel_job(session, job_id)
                return

            blog = generation_service.finalize_blog_result(
                session,
                job_id,
                output,
                commit=False,
            )
            if blog and blog.status == "completed":
                succeeded = job_service.mark_succeeded(
                    session,
                    job_id,
                    worker_id,
                    commit=False,
                )
                if succeeded and succeeded.status == JobStatus.SUCCEEDED.value:
                    session.commit()
                    await _publish(
                        job_id,
                        "job_completed",
                        {"status": "succeeded"},
                    )
                else:
                    session.rollback()
            elif blog and blog.status == "abandoned":
                before = job_service.get_job(session, job_id)
                already_cancelled = bool(
                    before and before.status == JobStatus.CANCELLED.value
                )
                job_service.cancel_job(session, job_id)
                if not already_cancelled:
                    await _publish(
                        job_id,
                        "job_cancelled",
                        {"status": "cancelled"},
                    )
            else:
                error = "Generation completed but the blog result could not be persisted."
                job_service.mark_failed(session, job_id, error)
                await _publish(
                    job_id,
                    "job_failed",
                    {"status": "failed", "error": error},
                )

    except generation_service.GenerationCancelled:
        with next(get_session()) as session:
            current = job_service.get_job(session, job_id)
            already_cancelled = bool(
                current and current.status == JobStatus.CANCELLED.value
            )
            job_service.cancel_job(session, job_id)
        if not already_cancelled:
            await _publish(
                job_id,
                "job_cancelled",
                {"status": "cancelled"},
            )
        logger.info("Job %s stopped after a cancellation request.", job_id)

    except asyncio.CancelledError:
        publish_payload = None
        with next(get_session()) as session:
            current = job_service.get_job(session, job_id)
            if not current or current.status != JobStatus.RUNNING.value:
                if current and current.status == JobStatus.CANCELLED.value:
                    job_service.cancel_job(session, job_id)
                return
            if current.timeout_at and utcnow() >= current.timeout_at:
                job_service.mark_timed_out(session, job_id)
                publish_payload = {
                    "status": "timed_out",
                    "error": current.error,
                }
            elif current.attempts < current.max_attempts:
                delay = job_service.retry_delay_seconds(current.attempts)
                job_service.mark_queued(
                    session,
                    job_id,
                    "Worker shut down before the job finished; the job was requeued.",
                    delay_seconds=delay,
                )
                raise
            else:
                error = "Worker shut down after the maximum number of attempts."
                job_service.mark_failed(session, job_id, error)
                publish_payload = {"status": "failed", "error": error}
        if publish_payload:
            await _publish(job_id, "job_failed", publish_payload)
        return

    except TimeoutError:
        with next(get_session()) as session:
            current = job_service.get_job(session, job_id)
            job_service.mark_timed_out(session, job_id)
            error = current.error if current else "Generation timed out."
        await _publish(
            job_id,
            "job_failed",
            {"status": "timed_out", "error": error},
        )
        logger.warning("Job %s exceeded its timeout.", job_id)

    except Exception as exc:
        capture_exception(exc)
        error = f"{type(exc).__name__}: {exc}"[:2000]
        logger.error("Job %s failed: %s", job_id, error, exc_info=True)
        publish_payload = None
        with next(get_session()) as session:
            current = job_service.get_job(session, job_id)
            if not current or current.status != JobStatus.RUNNING.value:
                return
            if current.attempts < current.max_attempts:
                delay = job_service.retry_delay_seconds(current.attempts)
                job_service.mark_queued(
                    session,
                    job_id,
                    error,
                    delay_seconds=delay,
                )
                raise Retry(defer=delay) from exc
            job_service.mark_failed(session, job_id, error)
            publish_payload = {"status": "failed", "error": error}
        if publish_payload:
            await _publish(job_id, "job_failed", publish_payload)

    finally:
        stop_heartbeat.set()
        heartbeat_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await heartbeat_task


async def startup(_ctx) -> None:
    if not settings.redis_url:
        raise RuntimeError("REDIS_URL is required to run the generation worker.")
    setup_observability("authograph-worker")
    instrument_database(engine)
    set_context(worker=worker_id)
    if settings.database_url.startswith("sqlite"):
        create_db_and_tables()
    logger.info("Generation worker %s started.", worker_id)


async def shutdown(_ctx) -> None:
    logger.info("Generation worker %s stopped.", worker_id)
    shutdown_tracing()


def _redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(settings.redis_url or "redis://localhost:6379/0")


class WorkerSettings:
    functions = [generate_blog_job, publish_publication_job]
    cron_jobs = [
        cron(reap_jobs, second={0, 30}, run_at_startup=True),
        cron(prune_expired_otps_job, hour=2, minute=30),
        cron(prune_job_events, hour=3, minute=0),
        cron(reconcile_credits_job, hour=4, minute=0),
        cron(audit_assets_job, weekday="sun", hour=5, minute=0),
        cron(publish_scheduled_job, second={0}),
        cron(refresh_linkedin_tokens_job, hour=5, minute=30),
    ]
    redis_settings = _redis_settings()
    queue_name = settings.job_queue_name
    max_jobs = settings.worker_max_jobs
    job_timeout = settings.job_timeout_seconds + 60
    max_tries = settings.job_max_attempts
    keep_result = 3600
    job_completion_wait = settings.job_shutdown_grace_seconds
    allow_abort_jobs = True
    retry_jobs = True
    health_check_interval = 30
    on_startup = startup
    on_shutdown = shutdown
