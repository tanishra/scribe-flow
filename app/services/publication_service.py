"""Durable publication attempts, retries, and token refresh."""

from __future__ import annotations

import json
import time
from dataclasses import replace
from datetime import timedelta

from sqlmodel import Session

from ..domain.publishing import retry_delay
from ..observability.metrics import (
    error_kind,
    record_publication,
    record_publish_failure,
)
from ..ports.publishers import (
    PublicationRequest,
    PublisherError,
    PublisherRegistry,
)
from ..ports.queue import Queue
from ..repositories.publications import PublicationRepository
from ..schemas.db_models import Blog
from ..schemas.db_models import Publication as PublicationRecord
from ..services import credential_service
from ..services.moderation_service import ModerationService
from ..settings import Settings, get_settings
from ..utils.time import utcnow
from .logging_service import logger


class PublicationService:
    def __init__(
        self,
        session: Session,
        publishers: PublisherRegistry,
        *,
        moderation: ModerationService | None = None,
        settings: Settings | None = None,
        queue: Queue | None = None,
    ) -> None:
        self.session = session
        self.publishers = publishers
        self.moderation = moderation
        self.settings = settings or get_settings()
        self.queue = queue

    async def validate_content(self, blog: Blog, content: str) -> None:
        from ..application.errors import ApplicationError

        if self.moderation:
            report = await self.moderation.scan(content)
            if report.flagged:
                raise ApplicationError(
                    "This article did not pass the moderation/PII gate."
                )
        if not self.settings.enforce_citation_gate or not blog.quality_json:
            return
        try:
            quality = json.loads(blog.quality_json)
        except (TypeError, ValueError):
            quality = {}
        mode = quality.get("mode")
        citation = quality.get("citation") or {}
        coverage = citation.get("coverage", 1.0)
        unsupported = citation.get("unsupported") or []
        if (
            mode in {"open_book", "hybrid"}
            and (
                coverage < self.settings.citation_coverage_target
                or unsupported
            )
        ):
            raise ApplicationError(
                "This article has unsupported claims. Repair citations "
                "before publishing."
            )
        originality = float(quality.get("originality", 0.0))
        if originality > self.settings.originality_threshold:
            raise ApplicationError(
                "This article has too much overlap with its sources. "
                "Review originality before publishing."
            )

    async def attempt(
        self,
        publication: PublicationRecord,
        blog: Blog,
        content: str,
        credential,
        *,
        title: str | None = None,
        existing_url: str | None = None,
    ) -> PublicationRecord:
        await self.validate_content(blog, content)
        publisher = self.publishers.get(publication.platform)
        request = PublicationRequest(
            secret=credential.secret,
            title=title or blog.title,
            content=content,
            canonical_url=self.settings.share_url(blog.job_id),
            description=blog.meta_description or "",
            keywords=blog.keywords or "",
            existing_url=existing_url,
            refresh_token=credential.refresh_token,
            config=credential.config,
        )
        publication.status = "publishing"
        publication.attempts += 1
        publication.locked_at = utcnow()
        publication.updated_at = utcnow()
        self.session.add(publication)
        self.session.commit()

        started = time.perf_counter()
        try:
            url = await publisher.publish(request)
        except PublisherError as exc:
            refreshed = await self._refresh_if_needed(
                publication,
                publisher,
                request,
                exc,
            )
            if refreshed:
                try:
                    url = await publisher.publish(refreshed)
                except PublisherError as retry_exc:
                    await self._record_failure(
                        publication,
                        retry_exc,
                        started=started,
                    )
                    raise
            else:
                await self._record_failure(
                    publication,
                    exc,
                    started=started,
                )
                raise
        except Exception as exc:
            await self._record_failure(
                publication,
                PublisherError(f"{type(exc).__name__}: {exc}"),
                started=started,
            )
            raise

        if not isinstance(url, str) or not url.startswith(
            ("https://", "http://")
        ):
            error = PublisherError(
                "Publisher returned an invalid URL.",
                status_code=502,
            )
            await self._record_failure(
                publication,
                error,
                started=started,
            )
            raise error

        publication.status = "published"
        publication.external_url = url
        publication.last_error = None
        publication.response_json = json.dumps({"url": url})
        publication.next_attempt_at = None
        publication.locked_at = None
        publication.updated_at = utcnow()
        self.session.add(publication)
        PublicationRepository(self.session).mark_published(
            blog,
            publication.platform,
            url,
        )
        self.session.commit()
        self.session.refresh(publication)
        record_publication(
            publication.platform,
            publication.status,
            time.perf_counter() - started,
        )
        return publication

    async def _refresh_if_needed(
        self,
        publication: PublicationRecord,
        publisher,
        request: PublicationRequest,
        error: PublisherError,
    ) -> PublicationRequest | None:
        if error.status_code not in {401, 403}:
            return None
        try:
            refreshed = await publisher.refresh(request)
        except Exception as exc:
            logger.warning("Publisher token refresh failed: %s", exc)
            return None
        if not refreshed:
            return None
        try:
            credential_service.set_credential(
                self.session,
                user_id=publication.user_id,
                provider=publication.platform,
                secret=refreshed.secret,
                config=request.config,
                refresh_token=refreshed.refresh_token,
                expires_at=refreshed.expires_at,
                actor_id=publication.user_id,
            )
        except Exception as exc:
            logger.warning("Could not persist refreshed publisher token: %s", exc)
            return None
        return replace(
            request,
            secret=refreshed.secret,
            refresh_token=refreshed.refresh_token,
        )

    async def _record_failure(
        self,
        publication: PublicationRecord,
        error: PublisherError,
        *,
        started: float | None = None,
    ) -> None:
        now = utcnow()
        record_publish_failure(publication.platform, error_kind(error))
        publication.last_error = str(error)[:2000]
        publication.updated_at = now
        if publication.attempts < publication.max_attempts:
            delay = retry_delay(
                publication.attempts,
                self.settings.publish_retry_base_seconds,
                self.settings.publish_retry_max_seconds,
            )
            publication.status = "retrying"
            publication.next_attempt_at = now + timedelta(seconds=delay)
        else:
            publication.status = "dead_letter"
            publication.next_attempt_at = None
        publication.locked_at = None
        publication.locked_by = None
        self.session.add(publication)
        self.session.commit()
        if started is not None:
            record_publication(
                publication.platform,
                publication.status,
                time.perf_counter() - started,
            )
        if (
            publication.status == "retrying"
            and self.queue is not None
            and publication.next_attempt_at is not None
        ):
            try:
                await self.queue.enqueue_publication(
                    publication.id or 0,
                    (publication.next_attempt_at - utcnow()).total_seconds(),
                )
            except Exception as exc:
                logger.error(
                    "Could not schedule publication retry %s: %s",
                    publication.id,
                    exc,
                )
