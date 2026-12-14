"""Arq worker for the publishing outbox."""

from __future__ import annotations

from datetime import timedelta

from arq import Retry

from app.application.errors import ApplicationError
from app.container import get_container
from app.database import get_session
from app.domain.publishing import retry_delay
from app.observability.jobs import job_run
from app.ports.publishers import PublicationRequest, PublisherError
from app.repositories.blogs import BlogRepository
from app.repositories.credentials import CredentialRepository
from app.repositories.publications import (
    PROVIDER_FIELDS,
    PublicationRepository,
)
from app.services import credential_service, storage_service
from app.services.logging_service import logger
from app.services.publication_service import PublicationService
from app.services.publishing_content import prepare_content
from app.settings import get_settings
from app.utils.time import utcnow

settings = get_settings()


def _dead_letter(publication, message: str) -> None:
    publication.status = "dead_letter"
    publication.last_error = message[:2000]
    publication.next_attempt_at = None
    publication.locked_at = None
    publication.locked_by = None
    publication.updated_at = utcnow()


def _publication_status(publication_id: int) -> str | None:
    with next(get_session()) as session:
        publication = PublicationRepository(session).get(publication_id)
        return publication.status if publication else None


async def publish_publication_job(
    _ctx,
    publication_id: int,
    trace_headers: dict[str, str] | None = None,
) -> None:
    async with job_run(
        "publication",
        str(publication_id),
        lambda: _publication_status(publication_id),
        trace_headers,
    ):
        await _publish_publication_job(_ctx, publication_id)


async def _publish_publication_job(_ctx, publication_id: int) -> None:
    with next(get_session()) as session:
        repository = PublicationRepository(session)
        publication = repository.get(publication_id)
        if not publication:
            logger.warning("Publication %s does not exist.", publication_id)
            return
        if not repository.claim(
            publication_id,
            locked_by="publishing-worker",
        ):
            current = repository.get(publication_id)
            logger.info(
                "Publication %s is %s or locked; worker skipping.",
                publication_id,
                current.status if current else "missing",
            )
            return
        session.expire(publication)
        session.refresh(publication)

        blog = BlogRepository(session).get(publication.job_id)
        if not blog:
            _dead_letter(publication, "Blog not found.")
            session.add(publication)
            session.commit()
            return
        content = storage_service.read_blog(blog.user_id, blog.job_id)
        if not content:
            _dead_letter(publication, "Blog content is empty.")
            session.add(publication)
            session.commit()
            return
        content = prepare_content(content, blog, session, settings=settings)
        try:
            credential = credential_service.resolve(
                session,
                user_id=publication.user_id,
                provider=publication.platform,
                actor_id=publication.user_id,
            )
        except credential_service.CredentialError as exc:
            _dead_letter(publication, str(exc))
            session.add(publication)
            session.commit()
            return

        field = PROVIDER_FIELDS.get(publication.platform)
        existing_url = getattr(blog, field, None) if field else None
        service = PublicationService(
            session,
            get_container().publishers,
            moderation=get_container().moderation,
            settings=settings,
        )
        try:
            await service.attempt(
                publication,
                blog,
                content,
                credential,
                title=blog.title,
                existing_url=existing_url,
            )
        except ApplicationError as exc:
            _dead_letter(publication, str(exc))
            session.add(publication)
            session.commit()
        except PublisherError as exc:
            current = repository.get(publication_id)
            if current and current.status == "retrying":
                delay = retry_delay(
                    current.attempts,
                    settings.publish_retry_base_seconds,
                    settings.publish_retry_max_seconds,
                )
                logger.warning(
                    "Publication %s failed; retrying in %.0fs: %s",
                    publication_id,
                    delay,
                    exc,
                )
                raise Retry(defer=delay) from exc
            raise


async def refresh_linkedin_tokens_job(_ctx) -> int:
    """Refresh LinkedIn tokens that expire within the next day."""
    if not settings.linkedin_client_id or not settings.linkedin_client_secret:
        return 0
    refreshed_count = 0
    with next(get_session()) as session:
        expiring = CredentialRepository(session).list_expiring(
            "linkedin",
            utcnow() + timedelta(days=1),
        )
        for credential in expiring:
            try:
                resolved = credential_service.resolve(
                    session,
                    user_id=credential.user_id,
                    provider="linkedin",
                    actor_id=credential.user_id,
                )
                request = PublicationRequest(
                    secret=resolved.secret,
                    title="",
                    content="",
                    canonical_url="",
                    refresh_token=resolved.refresh_token,
                    config=resolved.config,
                )
                refreshed = await get_container().publishers.get(
                    "linkedin"
                ).refresh(request)
                if refreshed:
                    credential_service.set_credential(
                        session,
                        user_id=credential.user_id,
                        provider="linkedin",
                        secret=refreshed.secret,
                        config=resolved.config,
                        refresh_token=refreshed.refresh_token,
                        expires_at=refreshed.expires_at,
                        actor_id=credential.user_id,
                    )
                    refreshed_count += 1
            except Exception as exc:
                logger.warning(
                    "Could not refresh LinkedIn token for user %s: %s",
                    credential.user_id,
                    exc,
                )
    return refreshed_count


async def publish_scheduled_job(_ctx) -> int:
    with next(get_session()) as session:
        due = PublicationRepository(session).list_due()
        work = [
            (
                publication.id,
                int(publication.next_attempt_at.timestamp())
                if publication.next_attempt_at
                else 0,
            )
            for publication in due
            if publication.id
        ]
    for publication_id, due_at in work:
        try:
            await get_container().queue.enqueue_publication(
                publication_id,
                suffix=f"due:{due_at}",
            )
        except Exception as exc:
            logger.error(
                "Could not enqueue due publication %s: %s",
                publication_id,
                exc,
            )
    return len(work)
