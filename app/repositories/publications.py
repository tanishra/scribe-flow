"""Publication state repository.

Publication URLs currently live on the Blog aggregate. This repository is the
single place that reads or mutates that publishing state.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import or_, update
from sqlmodel import select

from ..schemas.db_models import Blog
from ..schemas.db_models import Publication as PublicationRecord
from ..utils.time import utcnow
from .blogs import BlogRepository

PROVIDER_FIELDS = {
    "devto": "devto_url",
    "hashnode": "hashnode_url",
    "medium": "medium_url",
    "linkedin": "linkedin_url",
}


class PublicationRepository(BlogRepository):
    def get(self, publication_id: int) -> PublicationRecord | None:
        return self.session.get(PublicationRecord, publication_id)

    def get_by_key(self, idempotency_key: str) -> PublicationRecord | None:
        return self.session.exec(
            select(PublicationRecord).where(
                PublicationRecord.idempotency_key == idempotency_key
            )
        ).first()

    def add(self, publication: PublicationRecord) -> PublicationRecord:
        self.session.add(publication)
        return publication

    def list_for_job(self, job_id: str) -> list[PublicationRecord]:
        return list(
            self.session.exec(
                select(PublicationRecord)
                .where(PublicationRecord.job_id == job_id)
                .order_by(PublicationRecord.created_at.desc())
            ).all()
        )

    def list_recent(self, limit: int = 100) -> list[PublicationRecord]:
        return list(
            self.session.exec(
                select(PublicationRecord)
                .order_by(PublicationRecord.created_at.desc())
                .limit(limit)
            ).all()
        )

    def list_due(
        self,
        now: Optional[datetime] = None,
        stale_after_seconds: int = 900,
    ) -> list[PublicationRecord]:
        moment = now or utcnow()
        stale_cutoff = moment - timedelta(seconds=stale_after_seconds)
        return list(
            self.session.exec(
                select(PublicationRecord).where(
                    or_(
                        PublicationRecord.status.in_(
                            ["pending", "retrying", "scheduled"]
                        ),
                        (
                            (PublicationRecord.status == "publishing")
                            & or_(
                                PublicationRecord.locked_at.is_(None),
                                PublicationRecord.locked_at < stale_cutoff,
                            )
                        ),
                    ),
                    or_(
                        PublicationRecord.next_attempt_at.is_(None),
                        PublicationRecord.next_attempt_at <= moment,
                    ),
                )
            ).all()
        )

    def claim(
        self,
        publication_id: int,
        *,
        locked_by: str,
        now: Optional[datetime] = None,
        stale_after_seconds: int = 900,
    ) -> bool:
        """Atomically claim one due publication for a single attempt.

        Competing API/worker instances can race on the same row; only one
        UPDATE can match a row that has no fresh lock.
        """
        moment = now or utcnow()
        stale_cutoff = moment - timedelta(seconds=stale_after_seconds)
        result = self.session.execute(
            update(PublicationRecord)
            .where(
                PublicationRecord.id == publication_id,
                PublicationRecord.status.in_(
                    ["pending", "retrying", "scheduled", "publishing"]
                ),
                or_(
                    PublicationRecord.next_attempt_at.is_(None),
                    PublicationRecord.next_attempt_at <= moment,
                ),
                or_(
                    PublicationRecord.locked_at.is_(None),
                    PublicationRecord.locked_at < stale_cutoff,
                ),
            )
            .values(
                status="publishing",
                locked_at=moment,
                locked_by=locked_by,
                updated_at=moment,
            )
        )
        self.session.commit()
        return bool(result.rowcount)

    def mark_published(
        self,
        blog: Blog,
        provider: str,
        url: str,
    ) -> Blog:
        field = PROVIDER_FIELDS.get(provider)
        if not field:
            raise ValueError(f"Unknown publication provider: {provider}")
        setattr(blog, field, url)
        blog.updated_at = utcnow()
        self.session.add(blog)
        return blog

    def shared_url(self, blog: Blog) -> str | None:
        return blog.job_id if blog.is_public else None

    def published_counts(self) -> dict[str, int]:
        return {
            provider: self.count_published(field)
            for provider, field in PROVIDER_FIELDS.items()
        }
