"""Dev.to publishing route."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlmodel import Session

from ...database import get_session
from ...dependencies import get_current_user
from ...rate_limit import limiter
from ...repositories.blogs import BlogRepository
from ...schemas.db_models import User
from ...services.publishing_content import prepare_content
from ...settings import get_settings
from .common import (
    publish,
    read_blog_content,
    require_owned_blog,
    resolve_credential,
)

router = APIRouter()
settings = get_settings()


@router.post("/devto/{job_id}")
@limiter.limit("10/minute")
async def publish_to_devto(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
    scheduled_at: datetime | None = Query(default=None),
):
    db_blog = require_owned_blog(
        BlogRepository(session).get(job_id),
        current_user,
    )
    credential = resolve_credential(session, current_user.id or 0, "devto")
    content = prepare_content(
        read_blog_content(db_blog),
        db_blog,
        session,
        settings=settings,
    )
    action = "updated" if db_blog.devto_url else "posted"
    result = await publish(
        "devto",
        session,
        db_blog,
        credential,
        content,
        user_id=current_user.id or 0,
        is_admin=current_user.is_admin,
        title=db_blog.title,
        existing_url=db_blog.devto_url,
        scheduled_at=scheduled_at,
    )
    return {
        "status": "success",
        "message": f"Blog {action} successfully on Dev.to!",
        "url": result.url,
        "publication_id": result.publication_id,
        "publication_status": result.status,
    }
