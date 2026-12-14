"""GenerateBlog use case."""

from __future__ import annotations

import asyncio
from typing import Callable, Optional
from uuid import uuid4

from sqlmodel import Session

from ...ports.queue import Queue
from ...schemas.db_models import Blog, User
from ...services import job_service
from ...services.auth_service import create_stream_token
from ...services.credit_service import InsufficientCredits
from ...services.credit_service import credit_service as credits
from ...services.moderation_service import redact_pii
from ...settings import Settings, get_settings
from ..dto import GenerateBlogResult

LegacyScheduler = Callable[[str, str, str, int], Optional[asyncio.Task]]


class GenerateBlog:
    def __init__(
        self,
        session: Session,
        user: User,
        queue: Queue,
        *,
        settings: Settings | None = None,
        schedule_legacy: LegacyScheduler | None = None,
    ) -> None:
        self.session = session
        self.user = user
        self.queue = queue
        self.settings = settings or get_settings()
        self.schedule_legacy = schedule_legacy

    async def execute(
        self,
        topic: str,
        tone: str = "Professional",
        idempotency_key: str | None = None,
    ) -> GenerateBlogResult:
        topic = redact_pii(topic)
        if self.settings.use_durable_jobs:
            job, created = job_service.create_job(
                self.session,
                user=self.user,
                topic=topic,
                tone=tone,
                idempotency_key=idempotency_key,
            )
            if created or job.status == "queued":
                await self.queue.enqueue_generation(job.job_id, job.attempts)
            return GenerateBlogResult(
                job_id=job.job_id,
                status=job.status,
                stream_token=create_stream_token(
                    job.job_id,
                    self.user.id or 0,
                ),
            )

        job_id = uuid4().hex
        self.session.add(
            Blog(
                job_id=job_id,
                user_id=self.user.id,
                topic=topic,
                tone=tone,
                status="queued",
            )
        )
        try:
            credits.hold(
                self.session,
                self.user.id or 0,
                job_id,
                amount=1,
                commit=False,
            )
        except InsufficientCredits:
            self.session.rollback()
            raise
        self.session.commit()

        if self.schedule_legacy:
            self.schedule_legacy(job_id, topic, tone, self.user.id or 0)

        return GenerateBlogResult(
            job_id=job_id,
            status="queued",
            stream_token=create_stream_token(job_id, self.user.id or 0),
        )
