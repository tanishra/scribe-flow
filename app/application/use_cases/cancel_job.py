"""CancelJob use case."""

from __future__ import annotations

from typing import Callable

from sqlmodel import Session

from ...domain.jobs import is_terminal
from ...ports.events import EventPublisher
from ...repositories.blogs import BlogRepository
from ...schemas.db_models import User
from ...services import job_service
from ...services.credit_service import credit_service as credits
from ..errors import NotFoundError

LocalCanceller = Callable[[str], bool]


class CancelJob:
    def __init__(
        self,
        session: Session,
        user: User,
        publisher: EventPublisher,
        *,
        cancel_local: LocalCanceller | None = None,
    ) -> None:
        self.session = session
        self.user = user
        self.publisher = publisher
        self.cancel_local = cancel_local

    async def execute(self, job_id: str) -> str:
        db_blog = BlogRepository(self.session).get(job_id)
        if not db_blog or db_blog.user_id != self.user.id:
            raise NotFoundError("Job not found")

        job = job_service.get_job(self.session, job_id)
        if job:
            was_terminal = is_terminal(job.status)
            job_service.cancel_job(self.session, job_id, "Cancelled by user.")
            if not was_terminal:
                await self.publisher.publish(
                    job_id,
                    "job_cancelled",
                    {"status": "cancelled"},
                )
        elif db_blog.status in {"queued", "processing"}:
            credits.release(
                self.session,
                db_blog.user_id,
                job_id,
                commit=False,
            )
            db_blog.status = "abandoned"
            db_blog.error = "Cancelled by user."
            self.session.add(db_blog)
            self.session.commit()
            await self.publisher.publish(
                job_id,
                "job_cancelled",
                {"status": "cancelled"},
            )

        if self.cancel_local and self.cancel_local(job_id):
            return "Task termination signal sent locally and status marked globally."
        return (
            "Job marked as cancelled. The worker will stop at the next safe point."
        )
