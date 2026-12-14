"""Reap stale workers, time out stuck jobs, and recover lost queue entries."""

from __future__ import annotations

from app.database import get_session
from app.services import job_service, queue_service
from app.services.logging_service import logger


async def reap_once() -> list[job_service.ReapAction]:
    with next(get_session()) as session:
        actions = job_service.reap_stale(session)

    for action in actions:
        try:
            await queue_service.enqueue_recovery_job(
                action.job_id,
                defer_seconds=action.delay_seconds or None,
            )
        except queue_service.QueueUnavailable as exc:
            logger.error(
                "Reaper could not re-enqueue job %s (%s): %s",
                action.job_id,
                action.reason,
                exc,
            )
    return actions


async def reap_jobs(_ctx) -> int:
    """Arq cron entry point."""
    actions = await reap_once()
    if actions:
        logger.info("Reaper completed with %s action(s).", len(actions))
    return len(actions)
