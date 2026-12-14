"""Publish one existing blog to a platform as a post-deploy canary.

Usage:
    python scripts/publish_canary.py --job-id <job> --platform devto --yes
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.container import get_container
from app.database import get_session
from app.domain.publishing import content_version, idempotency_key
from app.repositories.blogs import BlogRepository
from app.repositories.publications import PublicationRepository
from app.schemas.db_models import Publication
from app.services import credential_service, storage_service
from app.services.publication_service import PublicationService
from app.services.publishing_content import prepare_content
from app.settings import get_settings
from app.utils.time import utcnow

settings = get_settings()


async def run(job_id: str, platform: str) -> None:
    container = get_container()
    with next(get_session()) as session:
        blog = BlogRepository(session).get(job_id)
        if not blog or blog.status != "completed":
            raise SystemExit("Completed blog not found.")
        content = storage_service.read_blog(blog.user_id, blog.job_id)
        if not content:
            raise SystemExit("Blog content is empty.")
        content = prepare_content(content, blog, session, settings=settings)
        credential = credential_service.resolve(
            session,
            user_id=blog.user_id,
            provider=platform,
            actor_id=blog.user_id,
        )
        version = content_version(content)
        key = idempotency_key(blog.job_id, platform, version)
        repository = PublicationRepository(session)
        publication = repository.get_by_key(key)
        if not publication:
            publication = Publication(
                user_id=blog.user_id,
                blog_id=blog.id or 0,
                job_id=blog.job_id,
                platform=platform,
                status="pending",
                idempotency_key=key,
                content_version=version,
                attempts=0,
                max_attempts=settings.publish_max_attempts,
                next_attempt_at=utcnow(),
            )
            repository.add(publication)
            session.commit()
            session.refresh(publication)
        result = await PublicationService(
            session,
            container.publishers,
            moderation=container.moderation,
            settings=settings,
        ).attempt(publication, blog, content, credential)
        print(f"{result.status}: {result.external_url}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--platform", required=True)
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()
    if not args.yes:
        raise SystemExit("Refusing to publish without --yes.")
    asyncio.run(run(args.job_id, args.platform))


if __name__ == "__main__":
    main()
