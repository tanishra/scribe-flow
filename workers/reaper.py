"""Reap stale workers, time out stuck jobs, and recover lost queue entries."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from app.adapters.events_postgres import event_store
from app.database import get_session
from app.services import (
    asset_service,
    audit_service,
    job_service,
    payment_service,
    queue_service,
)
from app.services.credit_service import reconcile_credits
from app.services.logging_service import logger
from app.settings import get_settings

settings = get_settings()


async def reap_once() -> list[job_service.ReapAction]:
    with next(get_session()) as session:
        actions = job_service.reap_stale(session)

    for action in actions:
        if action.terminal_event_type:
            try:
                await event_store.publish(
                    action.job_id,
                    action.terminal_event_type,
                    action.terminal_payload or {},
                )
            except Exception as exc:
                logger.error(
                    "Reaper could not publish %s for job %s: %s",
                    action.terminal_event_type,
                    action.job_id,
                    exc,
                )
            continue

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


async def prune_job_events(_ctx) -> int:
    """Delete events older than the configured retention window."""
    cutoff = datetime.utcnow() - timedelta(days=settings.job_event_retention_days)
    deleted = await asyncio.to_thread(event_store.prune_sync, cutoff)
    return deleted


def _run_credit_reconciliation() -> list[dict]:
    with next(get_session()) as session:
        return reconcile_credits(session) + payment_service.reconcile_payments(session)


async def audit_assets_job(_ctx) -> int:
    """Weekly report of orphaned assets and old failed/abandoned drafts."""
    cutoff = datetime.utcnow() - timedelta(days=settings.asset_retention_days)

    def _audit() -> tuple[int, int]:
        from sqlmodel import select

        from app.schemas.db_models import Blog

        with next(get_session()) as session:
            orphans = asset_service.orphaned_assets(session)
            old_drafts = session.exec(
                select(Blog).where(
                    Blog.updated_at < cutoff,
                    Blog.status.in_(["failed", "abandoned"]),
                )
            ).all()
            return len(orphans), len(old_drafts)

    orphan_count, old_draft_count = await asyncio.to_thread(_audit)
    if orphan_count or old_draft_count:
        logger.warning(
            "Asset audit: %s orphaned asset(s), %s old failed/abandoned draft(s).",
            orphan_count,
            old_draft_count,
        )
        with next(get_session()) as session:
            audit_service.record(
                session,
                actor_id=None,
                action="assets.cleanup_candidates",
                target_type="asset",
                metadata={
                    "orphaned_assets": orphan_count,
                    "old_drafts": old_draft_count,
                },
                commit=True,
            )
    return orphan_count + old_draft_count


async def reconcile_credits_job(_ctx) -> int:
    """Daily credit/payment reconciliation with an audit alert on mismatch."""
    mismatches = await asyncio.to_thread(_run_credit_reconciliation)
    if mismatches:
        logger.error("Credit reconciliation found %s mismatch(es).", len(mismatches))
        with next(get_session()) as session:
            audit_service.record(
                session,
                actor_id=None,
                action="credits.reconciliation_mismatch",
                target_type="credit_ledger",
                metadata={
                    "count": len(mismatches),
                    "mismatches": mismatches[:10],
                },
                commit=True,
            )
    return len(mismatches)
