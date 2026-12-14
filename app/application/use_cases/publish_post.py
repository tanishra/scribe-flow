"""PublishPost use case."""

from __future__ import annotations

import json

from sqlmodel import Session

from ...ports.publishers import PublicationRequest, PublisherRegistry
from ...repositories.publications import PublicationRepository
from ...schemas.db_models import Blog
from ...services.credential_service import ResolvedCredential
from ...services.moderation_service import ModerationService
from ...settings import get_settings
from ..dto import PublishResult
from ..errors import ApplicationError


class PublishPost:
    def __init__(
        self,
        session: Session,
        publishers: PublisherRegistry,
        *,
        credential: ResolvedCredential,
        moderation: ModerationService | None = None,
    ) -> None:
        self.session = session
        self.publishers = publishers
        self.settings = get_settings()
        self.credential = credential
        self.moderation = moderation

    async def execute(
        self,
        provider: str,
        blog: Blog,
        content: str,
        *,
        title: str | None = None,
        existing_url: str | None = None,
    ) -> PublishResult:
        if self.moderation:
            report = await self.moderation.scan(content)
            if report.flagged:
                raise ApplicationError(
                    "This article did not pass the moderation/PII gate."
                )

        if self.settings.enforce_citation_gate and blog.quality_json:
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
                and (coverage < self.settings.citation_coverage_target or unsupported)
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

        request = PublicationRequest(
            secret=self.credential.secret,
            title=title or blog.title,
            content=content,
            canonical_url=self.settings.share_url(blog.job_id),
            description=blog.meta_description or "",
            keywords=blog.keywords or "",
            existing_url=existing_url,
            config=self.credential.config,
        )
        url = await self.publishers.get(provider).publish(request)
        PublicationRepository(self.session).mark_published(blog, provider, url)
        self.session.commit()
        return PublishResult(provider=provider, url=url)
