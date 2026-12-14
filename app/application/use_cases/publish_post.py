"""PublishPost use case with a durable publication outbox."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlmodel import Session

from ...domain.publishing import content_version, idempotency_key
from ...ports.publishers import PublisherRegistry
from ...ports.queue import Queue
from ...repositories.publications import PublicationRepository
from ...schemas.db_models import Blog
from ...schemas.db_models import Publication as PublicationRecord
from ...services.credential_service import ResolvedCredential
from ...services.moderation_service import ModerationService
from ...services.publication_service import PublicationService
from ...settings import get_settings
from ...utils.time import utcnow
from ..dto import PublishResult
from ..errors import ApplicationError, PermissionDenied


class PublishPost:
    def __init__(
        self,
        session: Session,
        publishers: PublisherRegistry,
        *,
        credential: ResolvedCredential,
        moderation: ModerationService | None = None,
        user_id: int | None = None,
        is_admin: bool = False,
        queue: Queue | None = None,
    ) -> None:
        self.session = session
        self.publishers = publishers
        self.settings = get_settings()
        self.credential = credential
        self.moderation = moderation
        self.user_id = user_id
        self.is_admin = is_admin
        self.queue = queue
        self.repository = PublicationRepository(session)
        self.service = PublicationService(
            session,
            publishers,
            moderation=moderation,
            settings=self.settings,
            queue=queue,
        )

    async def execute(
        self,
        provider: str,
        blog: Blog,
        content: str,
        *,
        title: str | None = None,
        existing_url: str | None = None,
        scheduled_at: Optional[datetime] = None,
    ) -> PublishResult:
        if (
            self.user_id is not None
            and blog.user_id != self.user_id
            and not self.is_admin
        ):
            raise PermissionDenied("Blog not found or not owned by this user.")

        version = content_version(content)
        key = idempotency_key(blog.job_id, provider, version)
        publication = self.repository.get_by_key(key)
        if publication:
            if publication.status == "published" and publication.external_url:
                return PublishResult(
                    provider=provider,
                    url=publication.external_url,
                    status="published",
                    publication_id=publication.id or 0,
                )
            if publication.status in {"pending", "publishing", "scheduled"}:
                return PublishResult(
                    provider=provider,
                    url=None,
                    status=publication.status,
                    publication_id=publication.id or 0,
                )
            if (
                publication.status == "retrying"
                and publication.next_attempt_at is not None
                and publication.next_attempt_at > utcnow()
            ):
                return PublishResult(
                    provider=provider,
                    url=None,
                    status="retrying",
                    publication_id=publication.id or 0,
                )
            if publication.status == "dead_letter":
                raise ApplicationError(
                    "This publication exhausted its retries. Retry it explicitly."
                )

        await self.service.validate_content(blog, content)

        if publication is None:
            publication = PublicationRecord(
                user_id=blog.user_id,
                blog_id=blog.id or 0,
                job_id=blog.job_id,
                platform=provider,
                status="pending",
                idempotency_key=key,
                content_version=version,
                attempts=0,
                max_attempts=self.settings.publish_max_attempts,
                next_attempt_at=scheduled_at or utcnow(),
                scheduled_at=scheduled_at,
            )
            self.repository.add(publication)
            self.session.commit()
            self.session.refresh(publication)

        if publication.status == "scheduled":
            return PublishResult(
                provider=provider,
                url=None,
                status="scheduled",
                publication_id=publication.id or 0,
            )

        if scheduled_at and scheduled_at > utcnow():
            publication.status = "scheduled"
            publication.scheduled_at = scheduled_at
            publication.next_attempt_at = scheduled_at
            publication.updated_at = utcnow()
            self.session.add(publication)
            self.session.commit()
            if self.queue:
                await self.queue.enqueue_publication(
                    publication.id or 0,
                    max(0.0, (scheduled_at - utcnow()).total_seconds()),
                )
            return PublishResult(
                provider=provider,
                url=None,
                status="scheduled",
                publication_id=publication.id or 0,
            )

        if self.settings.publish_async and self.queue:
            publication.status = "pending"
            publication.next_attempt_at = utcnow()
            publication.updated_at = utcnow()
            self.session.add(publication)
            self.session.commit()
            await self.queue.enqueue_publication(publication.id or 0)
            return PublishResult(
                provider=provider,
                url=None,
                status="pending",
                publication_id=publication.id or 0,
            )

        publication_id = publication.id or 0
        if not self.repository.claim(
            publication_id,
            locked_by=f"api:{self.user_id or 0}",
        ):
            self.session.expire(publication)
            self.session.refresh(publication)
            return PublishResult(
                provider=provider,
                url=publication.external_url,
                status=publication.status,
                publication_id=publication_id,
            )
        self.session.expire(publication)
        self.session.refresh(publication)

        publication = await self.service.attempt(
            publication,
            blog,
            content,
            self.credential,
            title=title,
            existing_url=existing_url,
        )
        return PublishResult(
            provider=provider,
            url=publication.external_url,
            status=publication.status,
            publication_id=publication.id or 0,
        )
