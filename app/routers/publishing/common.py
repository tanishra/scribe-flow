"""Shared publishing helpers for platform routes."""

from __future__ import annotations

import re

from fastapi import HTTPException
from sqlmodel import Session

from ...application.errors import ApplicationError
from ...container import get_container
from ...modules.publishing import PublishPost
from ...ports.publishers import PublisherError
from ...schemas.db_models import Blog, User
from ...services import credential_service, storage_service
from ...services.logging_service import logger

_ASSET_PATH_RE = re.compile(r"/api/v1/assets/([A-Za-z0-9._-]+)/([^)\s\"']+)")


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
    backend_url = backend_url.rstrip("/")

    def replace(match: re.Match) -> str:
        job_id, raw_filename = match.group(1), match.group(2)
        filename = raw_filename.split("?", 1)[0]
        try:
            signed = storage_service.signed_asset_url(
                db_blog.user_id,
                job_id,
                filename,
                expires_seconds=7 * 24 * 60 * 60,
            )
        except ValueError:
            signed = None
        if signed:
            return signed if signed.startswith("http") else f"{backend_url}{signed}"
        return f"{backend_url}{match.group(0)}"

    return _ASSET_PATH_RE.sub(replace, content)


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
    title: str,
    existing_url: str | None = None,
) -> str:
    try:
        result = await PublishPost(
            session,
            get_container().publishers,
            credential=credential,
            moderation=get_container().moderation,
        ).execute(
            provider,
            db_blog,
            content,
            title=title,
            existing_url=existing_url,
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
    return result.url
