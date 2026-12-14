"""LinkedIn teaser and publish routes."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from sqlmodel import Session

from ...container import get_container
from ...database import get_session
from ...dependencies import get_current_user
from ...rate_limit import limiter
from ...repositories.blogs import BlogRepository
from ...schemas.db_models import User
from ...services.linkedin_service import LinkedInService
from ...services.logging_service import logger
from .common import publish, read_blog_content, require_owned_blog, resolve_credential

router = APIRouter()


@router.get("/linkedin/teaser/{job_id}")
@limiter.limit("10/minute")
async def get_linkedin_teaser(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    db_blog = require_owned_blog(
        BlogRepository(session).get(job_id),
        current_user,
    )
    content = read_blog_content(db_blog)
    try:
        teaser = await LinkedInService(
            get_container().llm
        ).generate_teaser(content, db_blog.title)
        return {"teaser": teaser}
    except Exception as exc:
        logger.error("Failed to generate LinkedIn teaser: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="AI failed to generate teaser.",
        ) from exc


@router.post("/linkedin/{job_id}")
@limiter.limit("10/minute")
async def publish_to_linkedin(
    request: Request,
    job_id: str,
    teaser_text: str = Body(..., embed=True),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
    scheduled_at: datetime | None = Query(default=None),
):
    db_blog = require_owned_blog(
        BlogRepository(session).get(job_id),
        current_user,
    )
    credential = resolve_credential(session, current_user.id or 0, "linkedin")
    result = await publish(
        "linkedin",
        session,
        db_blog,
        credential,
        teaser_text,
        user_id=current_user.id or 0,
        is_admin=current_user.is_admin,
        title=db_blog.title,
        scheduled_at=scheduled_at,
    )
    return {
        "status": "success",
        "message": "Successfully posted to LinkedIn!",
        "url": result.url,
        "publication_id": result.publication_id,
        "publication_status": result.status,
    }
