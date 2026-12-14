"""Publication state repository.

Publication URLs currently live on the Blog aggregate. This repository is the
single place that reads or mutates that publishing state.
"""

from __future__ import annotations

from datetime import datetime

from ..schemas.db_models import Blog
from .blogs import BlogRepository

PROVIDER_FIELDS = {
    "devto": "devto_url",
    "hashnode": "hashnode_url",
    "medium": "medium_url",
    "linkedin": "linkedin_url",
}


class PublicationRepository(BlogRepository):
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
        blog.updated_at = datetime.utcnow()
        self.session.add(blog)
        return blog

    def shared_url(self, blog: Blog) -> str | None:
        return blog.job_id if blog.is_public else None

    def published_counts(self) -> dict[str, int]:
        return {
            provider: self.count_published(field)
            for provider, field in PROVIDER_FIELDS.items()
        }
