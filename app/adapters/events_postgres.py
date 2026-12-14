"""Postgres-backed append-only job event log."""

from __future__ import annotations

import asyncio
import json
import threading
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import delete, func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ..database import engine
from ..schemas.db_models import Blog, Job, JobEvent
from ..services.logging_service import logger


class EventStoreError(RuntimeError):
    pass


_job_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _job_lock(job_id: str) -> threading.Lock:
    with _locks_guard:
        lock = _job_locks.get(job_id)
        if lock is None:
            lock = threading.Lock()
            _job_locks[job_id] = lock
        return lock


def _jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, tuple):
        return [_jsonable(item) for item in value]
    return value


def _mirror_blog(
    session: Session,
    job_id: str,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
    if not blog:
        return

    if event_type == "thought":
        message = payload.get("message")
        if message:
            try:
                thoughts = json.loads(blog.thoughts_json or "[]")
            except (TypeError, ValueError):
                thoughts = []
            if not isinstance(thoughts, list):
                thoughts = []
            thoughts.append(str(message))
            blog.thoughts_json = json.dumps(thoughts[-200:])
    elif event_type == "content_updated":
        content = payload.get("content")
        if isinstance(content, str):
            blog.intermediate_content = content
    elif event_type == "plan_created":
        plan = payload.get("plan")
        if plan:
            blog.plan_json = json.dumps(_jsonable(plan))
    elif event_type == "evidence_found":
        evidence = payload.get("evidence")
        if isinstance(evidence, list):
            blog.evidence_json = json.dumps(_jsonable(evidence))
    elif event_type == "seo_ready":
        if isinstance(payload.get("meta_description"), str):
            blog.meta_description = payload["meta_description"]
        if isinstance(payload.get("keywords"), str):
            blog.keywords = payload["keywords"]

    session.add(blog)


class PostgresEventStore:
    async def publish(
        self,
        job_id: str,
        event_type: str,
        payload: Optional[dict[str, Any]] = None,
    ) -> None:
        await asyncio.to_thread(
            self._append_sync,
            job_id,
            event_type,
            payload or {},
        )

    def _append_sync(
        self,
        job_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> JobEvent:
        normalized = _jsonable(payload)
        if not isinstance(normalized, dict):
            normalized = {"value": normalized}

        with _job_lock(job_id):
            for attempt in range(5):
                try:
                    with Session(engine) as session:
                        # The row lock serializes sequence allocation across
                        # workers. Legacy Blog-only jobs rely on the process
                        # lock and the unique constraint retry.
                        session.exec(
                            select(Job)
                            .where(Job.job_id == job_id)
                            .with_for_update()
                        ).first()
                        last = session.exec(
                            select(func.max(JobEvent.seq)).where(
                                JobEvent.job_id == job_id
                            )
                        ).one()
                        seq = int(last or 0) + 1
                        event = JobEvent(
                            job_id=job_id,
                            seq=seq,
                            type=event_type,
                            payload_json=json.dumps(normalized, default=str),
                        )
                        session.add(event)
                        _mirror_blog(session, job_id, event_type, normalized)
                        session.commit()
                        session.refresh(event)
                        return event
                except IntegrityError as exc:
                    if attempt == 4:
                        raise EventStoreError(
                            "Could not allocate a job event sequence."
                        ) from exc
                    continue

        raise EventStoreError("Could not append a job event.")

    def list_after_sync(
        self,
        job_id: str,
        after: int = 0,
        limit: int = 100,
    ) -> list[JobEvent]:
        with Session(engine) as session:
            return list(
                session.exec(
                    select(JobEvent)
                    .where(
                        JobEvent.job_id == job_id,
                        JobEvent.seq > after,
                    )
                    .order_by(JobEvent.seq)
                    .limit(limit)
                ).all()
            )

    async def list_after(
        self,
        job_id: str,
        after: int = 0,
        limit: int = 100,
    ) -> list[JobEvent]:
        return await asyncio.to_thread(self.list_after_sync, job_id, after, limit)

    def prune_sync(self, before: datetime) -> int:
        with Session(engine) as session:
            result = session.execute(
                delete(JobEvent).where(JobEvent.created_at < before)
            )
            session.commit()
            deleted = result.rowcount or 0
        if deleted:
            logger.info("Pruned %s job event(s) older than %s.", deleted, before)
        return deleted

    async def prune(self, before: datetime) -> int:
        return await asyncio.to_thread(self.prune_sync, before)


event_store = PostgresEventStore()


class PostgresEventBus(PostgresEventStore):
    """Named adapter that satisfies the full event-bus port."""


event_bus = PostgresEventBus()
