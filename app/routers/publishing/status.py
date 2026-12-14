"""Publication status and explicit retry routes."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from ...container import get_container
from ...database import get_session
from ...dependencies import get_current_user
from ...repositories.blogs import BlogRepository
from ...repositories.publications import PublicationRepository
from ...schemas.db_models import User
from ...utils.time import utcnow
from .common import require_owned_blog

router = APIRouter()


@router.get("/status/{job_id}")
async def publication_status(
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    blog = require_owned_blog(
        BlogRepository(session).get(job_id),
        current_user,
    )
    publications = PublicationRepository(session).list_for_job(blog.job_id)
    return [
        {
            "id": publication.id,
            "platform": publication.platform,
            "status": publication.status,
            "url": publication.external_url,
            "attempts": publication.attempts,
            "max_attempts": publication.max_attempts,
            "last_error": publication.last_error,
            "next_attempt_at": publication.next_attempt_at,
            "scheduled_at": publication.scheduled_at,
            "updated_at": publication.updated_at,
        }
        for publication in publications
    ]


@router.post("/publications/{publication_id}/retry")
async def retry_publication(
    publication_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    repository = PublicationRepository(session)
    publication = repository.get(publication_id)
    if not publication:
        raise HTTPException(status_code=404, detail="Publication not found.")
    blog = BlogRepository(session).get(publication.job_id)
    require_owned_blog(blog, current_user)
    if publication.status == "published":
        return {
            "status": "published",
            "url": publication.external_url,
        }
    if (
        publication.status == "publishing"
        and publication.locked_at is not None
        and utcnow() - publication.locked_at < timedelta(minutes=15)
    ):
        raise HTTPException(
            status_code=409,
            detail="This publication is already in progress.",
        )
    publication.status = "pending"
    publication.attempts = 0
    publication.last_error = None
    publication.next_attempt_at = utcnow()
    publication.locked_at = None
    publication.locked_by = None
    publication.updated_at = utcnow()
    session.add(publication)
    session.commit()
    try:
        await get_container().queue.enqueue_publication(publication.id or 0)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="The publishing queue is unavailable.",
        ) from exc
    return {
        "status": "pending",
        "publication_id": publication.id,
    }
