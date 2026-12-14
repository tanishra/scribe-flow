"""Durable job lifecycle, idempotency, retries, and reaping."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ..domain.jobs import JobStatus, ensure_transition, is_terminal
from ..schemas.db_models import Blog, Job, User
from ..services.credit_service import (
    credit_service as credits,
)
from ..settings import get_settings
from .logging_service import logger

settings = get_settings()


class JobError(Exception):
    """Base class for safe job errors."""


class JobNotFound(JobError):
    pass


@dataclass(frozen=True)
class ReapAction:
    job_id: str
    attempts: int
    delay_seconds: float
    reason: str
    terminal_event_type: Optional[str] = None
    terminal_payload: Optional[dict] = None


def retry_delay_seconds(attempts: int) -> float:
    """Exponential backoff capped at the configured maximum."""
    exponent = max(0, attempts - 1)
    return float(
        min(
            settings.job_retry_base_seconds * (2**exponent),
            settings.job_retry_max_seconds,
        )
    )


def get_job(
    session: Session,
    job_id: str,
    *,
    for_update: bool = False,
) -> Job | None:
    statement = select(Job).where(Job.job_id == job_id)
    if for_update:
        statement = statement.with_for_update()
    return session.exec(statement).first()


def _get_blog(session: Session, job_id: str) -> Blog | None:
    return session.exec(select(Blog).where(Blog.job_id == job_id)).first()


def create_job(
    session: Session,
    *,
    user: User,
    topic: str,
    tone: str,
    idempotency_key: Optional[str] = None,
    mode: str = "blog",
) -> tuple[Job, bool]:
    """Create a job and debit one credit, or return the existing idempotent job."""
    key = idempotency_key.strip() if idempotency_key else None

    if key:
        existing = session.exec(
            select(Job).where(
                Job.user_id == user.id,
                Job.idempotency_key == key,
            )
        ).first()
        if existing:
            return existing, False

    job_id = uuid4().hex
    try:
        credits.hold(
            session,
            user.id or 0,
            job_id,
            amount=1,
            commit=False,
        )
    except Exception:
        session.rollback()
        raise

    job = Job(
        job_id=job_id,
        user_id=user.id or 0,
        status=JobStatus.QUEUED.value,
        topic=topic,
        tone=tone,
        mode=mode,
        idempotency_key=key,
        attempts=0,
        max_attempts=settings.job_max_attempts,
    )
    blog = Blog(
        job_id=job_id,
        user_id=user.id or 0,
        topic=topic,
        tone=tone,
        status="queued",
    )
    session.add(job)
    session.add(blog)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        if key:
            existing = session.exec(
                select(Job).where(
                    Job.user_id == user.id,
                    Job.idempotency_key == key,
                )
            ).first()
            if existing:
                managed_user = session.get(User, user.id)
                if managed_user:
                    session.refresh(managed_user)
                return existing, False
        raise

    managed_user = session.get(User, user.id)
    if managed_user:
        session.refresh(managed_user)
    session.refresh(job)
    return job, True


def mark_running(
    session: Session,
    job_id: str,
    worker_id: str,
) -> Job | None:
    """Claim a queued job for this worker and extend its timeout."""
    job = get_job(session, job_id, for_update=True)
    if (
        not job
        or is_terminal(job.status)
        or job.status != JobStatus.QUEUED.value
        or job.cancel_requested_at is not None
    ):
        return None

    now = datetime.utcnow()
    ensure_transition(job.status, JobStatus.RUNNING)
    job.status = JobStatus.RUNNING.value
    job.attempts += 1
    job.locked_by = worker_id
    job.locked_at = now
    job.heartbeat_at = now
    job.timeout_at = now + timedelta(seconds=settings.job_timeout_seconds)
    job.next_retry_at = None
    job.error = None
    job.updated_at = now

    blog = _get_blog(session, job_id)
    if blog:
        blog.status = "processing"
        blog.error = None
        if job.attempts == 1:
            blog.thoughts_json = "[]"
            blog.intermediate_content = ""
        blog.updated_at = now
        session.add(blog)

    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def heartbeat(session: Session, job_id: str, worker_id: str) -> str | None:
    """Refresh the heartbeat or report a terminal/timeout state."""
    job = get_job(session, job_id)
    if not job:
        return None
    if job.status != JobStatus.RUNNING.value or job.locked_by != worker_id:
        return job.status

    now = datetime.utcnow()
    if job.timeout_at and now >= job.timeout_at:
        return JobStatus.TIMED_OUT.value

    job.heartbeat_at = now
    job.updated_at = now
    session.add(job)
    session.commit()
    return JobStatus.RUNNING.value


def is_cancelled(session: Session, job_id: str) -> bool:
    job = get_job(session, job_id)
    if job and (
        job.status == JobStatus.CANCELLED.value
        or job.cancel_requested_at is not None
    ):
        return True
    blog = _get_blog(session, job_id)
    return bool(blog and blog.status == "abandoned")


def mark_succeeded(
    session: Session,
    job_id: str,
    worker_id: Optional[str] = None,
    *,
    commit: bool = True,
) -> Job | None:
    job = get_job(session, job_id, for_update=True)
    if not job or job.status != JobStatus.RUNNING.value:
        return job
    if worker_id and job.locked_by and job.locked_by != worker_id:
        return job

    credits.capture(session, job.user_id, job_id, commit=False)
    ensure_transition(job.status, JobStatus.SUCCEEDED)
    now = datetime.utcnow()
    job.status = JobStatus.SUCCEEDED.value
    job.error = None
    job.locked_by = None
    job.locked_at = None
    job.heartbeat_at = now
    job.timeout_at = None
    job.next_retry_at = None
    job.updated_at = now
    session.add(job)
    if commit:
        session.commit()
        session.refresh(job)
    return job


def mark_queued(
    session: Session,
    job_id: str,
    error: str,
    *,
    delay_seconds: Optional[float] = None,
    commit: bool = True,
) -> Job | None:
    job = get_job(session, job_id, for_update=True)
    if not job or is_terminal(job.status):
        return job

    ensure_transition(job.status, JobStatus.QUEUED)
    now = datetime.utcnow()
    delay = retry_delay_seconds(job.attempts) if delay_seconds is None else delay_seconds
    job.status = JobStatus.QUEUED.value
    job.error = error
    job.locked_by = None
    job.locked_at = None
    job.heartbeat_at = None
    job.timeout_at = None
    job.next_retry_at = now + timedelta(seconds=delay)
    job.updated_at = now
    session.add(job)

    blog = _get_blog(session, job_id)
    if blog:
        blog.status = "queued"
        blog.error = error
        blog.updated_at = now
        session.add(blog)

    if commit:
        session.commit()
        session.refresh(job)
    return job


def mark_failed(
    session: Session,
    job_id: str,
    error: str,
    *,
    commit: bool = True,
) -> Job | None:
    job = get_job(session, job_id, for_update=True)
    if not job or is_terminal(job.status):
        return job

    credits.release(session, job.user_id, job_id, commit=False)
    ensure_transition(job.status, JobStatus.FAILED)
    now = datetime.utcnow()
    job.status = JobStatus.FAILED.value
    job.error = error
    job.locked_by = None
    job.locked_at = None
    job.heartbeat_at = now
    job.timeout_at = None
    job.next_retry_at = None
    job.updated_at = now
    session.add(job)

    blog = _get_blog(session, job_id)
    if blog:
        blog.status = "failed"
        blog.error = error
        blog.updated_at = now
        session.add(blog)

    if commit:
        session.commit()
        session.refresh(job)
    return job


def mark_timed_out(
    session: Session,
    job_id: str,
    *,
    commit: bool = True,
) -> Job | None:
    job = get_job(session, job_id, for_update=True)
    if not job or job.status != JobStatus.RUNNING.value:
        return job

    credits.release(session, job.user_id, job_id, commit=False)
    ensure_transition(job.status, JobStatus.TIMED_OUT)
    now = datetime.utcnow()
    error = f"Generation timed out after {settings.job_timeout_seconds} seconds."
    job.status = JobStatus.TIMED_OUT.value
    job.error = error
    job.locked_by = None
    job.locked_at = None
    job.heartbeat_at = now
    job.timeout_at = None
    job.next_retry_at = None
    job.updated_at = now
    session.add(job)

    blog = _get_blog(session, job_id)
    if blog:
        blog.status = "failed"
        blog.error = error
        blog.updated_at = now
        session.add(blog)

    if commit:
        session.commit()
        session.refresh(job)
    return job


def cancel_job(session: Session, job_id: str, reason: str = "Cancelled by user.") -> Job | None:
    """Cancel a job and refund its credit exactly once."""
    job = get_job(session, job_id, for_update=True)
    if not job or is_terminal(job.status):
        return job

    credits.release(session, job.user_id, job_id, commit=False)
    ensure_transition(job.status, JobStatus.CANCELLED)
    now = datetime.utcnow()
    job.status = JobStatus.CANCELLED.value
    job.error = reason
    job.cancel_requested_at = now
    job.locked_by = None
    job.locked_at = None
    job.heartbeat_at = now
    job.timeout_at = None
    job.next_retry_at = None
    job.updated_at = now
    session.add(job)

    blog = _get_blog(session, job_id)
    if blog and blog.status in {"queued", "processing"}:
        blog.status = "abandoned"
        blog.error = reason
        blog.updated_at = now
        session.add(blog)
        job.credit_refunded = True

    session.commit()
    session.refresh(job)
    return job


def reap_stale(
    session: Session,
    *,
    now: Optional[datetime] = None,
    stale_seconds: Optional[int] = None,
) -> list[ReapAction]:
    """Requeue stale/heartbeat-lost jobs, recover queued jobs, and time out runners."""
    now = now or datetime.utcnow()
    stale_after = stale_seconds or settings.job_stale_seconds
    actions: list[ReapAction] = []

    running = session.exec(
        select(Job).where(Job.status == JobStatus.RUNNING.value)
    ).all()
    for job in running:
        if job.cancel_requested_at is not None:
            cancel_job(session, job.job_id, "Cancellation was requested.")
            actions.append(
                ReapAction(
                    job_id=job.job_id,
                    attempts=job.attempts,
                    delay_seconds=0.0,
                    reason="cancel_requested",
                    terminal_event_type="job_cancelled",
                    terminal_payload={"status": "cancelled"},
                )
            )
            continue
        if job.timeout_at and job.timeout_at <= now:
            mark_timed_out(session, job.job_id, commit=False)
            actions.append(
                ReapAction(
                    job_id=job.job_id,
                    attempts=job.attempts,
                    delay_seconds=0.0,
                    reason="timeout",
                    terminal_event_type="job_failed",
                    terminal_payload={
                        "status": "timed_out",
                        "error": job.error,
                    },
                )
            )
            continue

        heartbeat_at = job.heartbeat_at or job.locked_at
        if not heartbeat_at or heartbeat_at > now - timedelta(seconds=stale_after):
            continue

        if job.attempts >= job.max_attempts:
            error = "Worker heartbeat was lost after the maximum number of attempts."
            mark_failed(session, job.job_id, error, commit=False)
            actions.append(
                ReapAction(
                    job_id=job.job_id,
                    attempts=job.attempts,
                    delay_seconds=0.0,
                    reason="stale_max_attempts",
                    terminal_event_type="job_failed",
                    terminal_payload={"status": "failed", "error": error},
                )
            )
            continue

        delay = retry_delay_seconds(job.attempts)
        mark_queued(
            session,
            job.job_id,
            "Worker heartbeat was lost; the job was requeued.",
            delay_seconds=delay,
            commit=False,
        )
        actions.append(
            ReapAction(
                job_id=job.job_id,
                attempts=job.attempts,
                delay_seconds=delay,
                reason="stale_heartbeat",
            )
        )

    # Recover jobs that were committed but never made it into Redis, or whose
    # queue entry was lost. The recovery delay avoids racing the normal enqueue.
    recover_before = now - timedelta(seconds=settings.job_recovery_seconds)
    queued = session.exec(
        select(Job).where(
            Job.status == JobStatus.QUEUED.value,
            Job.updated_at <= recover_before,
        )
    ).all()
    for job in queued:
        if job.next_retry_at and job.next_retry_at > now:
            continue
        job.next_retry_at = now + timedelta(seconds=settings.job_recovery_seconds)
        job.updated_at = now
        session.add(job)
        actions.append(
            ReapAction(
                job_id=job.job_id,
                attempts=job.attempts,
                delay_seconds=0.0,
                reason="queued_recovery",
            )
        )

    session.commit()
    if actions:
        logger.info("Reaper scheduled %s job(s).", len(actions))
    return actions


def list_jobs(
    session: Session,
    *,
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Job]:
    statement = select(Job)
    if status:
        statement = statement.where(Job.status == status)
    return list(
        session.exec(
            statement.order_by(Job.created_at.desc()).offset(offset).limit(limit)
        ).all()
    )
