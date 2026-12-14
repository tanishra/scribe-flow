"""Shared publishing helpers for platform routes."""

from __future__ import annotations

from fastapi import HTTPException
from sqlmodel import Session

from ...application.dto import PublishResult
from ...application.errors import ApplicationError
from ...container import get_container
from ...modules.publishing import PublishPost
from ...ports.publishers import PublisherError
from ...schemas.db_models import Blog, User
from ...services import credential_service, storage_service
from ...services.logging_service import logger
from ...services.publishing_content import prepare_content


def require_owned_blog(db_blog: Blog | None, current_user: User) -> Blog:
    if not db_blog or db_blog.status != "completed":
        raise HTTPException(status_code=404, detail="Blog not found or not completed.")
    if db_blog.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=404, detail="Blog not found or not completed.")
    return db_blog


def read_blog_content(db_blog: Blog) -> str:
    content = storage_service.read_blog(db_blog.user_id, db_blog.job_id)
    if not content:
        raise HTTPException(status_code=400, detail="Blog content is empty.")
    return content


def absolute_asset_urls(content: str, backend_url: str, db_blog: Blog) -> str:
    # Compatibility wrapper for callers that only have the blog metadata.
    from sqlmodel import Session

    from ...database import engine

    with Session(engine) as session:
        return prepare_content(
            content,
            db_blog,
            session,
            backend_url=backend_url,
        )


def resolve_credential(session: Session, user_id: int, provider: str):
    try:
        return credential_service.resolve(
            session,
            user_id=user_id,
            provider=provider,
            actor_id=user_id,
        )
    except credential_service.CredentialError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


async def publish(
    provider: str,
    session: Session,
    db_blog: Blog,
    credential,
    content: str,
    *,
    user_id: int,
    is_admin: bool,
    title: str,
    existing_url: str | None = None,
    scheduled_at=None,
) -> PublishResult:
    try:
        result = await PublishPost(
            session,
            get_container().publishers,
            credential=credential,
            moderation=get_container().moderation,
            user_id=user_id,
            is_admin=is_admin,
            queue=get_container().queue,
        ).execute(
            provider,
            db_blog,
            content,
            title=title,
            existing_url=existing_url,
            scheduled_at=scheduled_at,
        )
    except ApplicationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc
    except PublisherError as exc:
        logger.error("%s publishing failed: %s", provider, exc)
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc
    return result
