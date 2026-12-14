"""Durable job aggregate repository."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import func
from sqlmodel import select

from ..schemas.db_models import Job
from .base import Repository


class JobRepository(Repository):
    def get(self, job_id: str, *, for_update: bool = False) -> Job | None:
        statement = select(Job).where(Job.job_id == job_id)
        if for_update:
            statement = statement.with_for_update()
        return self.session.exec(statement).first()

    def add(self, job: Job) -> Job:
        self.session.add(job)
        return job

    def find_by_idempotency(
        self,
        user_id: int,
        key: str,
    ) -> Job | None:
        return self.session.exec(
            select(Job).where(
                Job.user_id == user_id,
                Job.idempotency_key == key,
            )
        ).first()

    def list_by_status(self, status: str) -> list[Job]:
        return list(
            self.session.exec(
                select(Job).where(Job.status == status)
            ).all()
        )

    def list_queued_before(self, cutoff: datetime) -> list[Job]:
        return list(
            self.session.exec(
                select(Job).where(
                    Job.status == "queued",
                    Job.updated_at <= cutoff,
                )
            ).all()
        )

    def list_all(
        self,
        *,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Job]:
        statement = select(Job)
        if status:
            statement = statement.where(Job.status == status)
        return list(
            self.session.exec(
                statement.order_by(Job.created_at.desc())
                .offset(offset)
                .limit(limit)
            ).all()
        )

    def count(self) -> int:
        return int(self.session.exec(select(func.count(Job.id))).one() or 0)
