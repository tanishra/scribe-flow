"""Dev.to publishing route."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session

from ...database import get_session
from ...dependencies import get_current_user
from ...rate_limit import limiter
from ...repositories.blogs import BlogRepository
from ...schemas.db_models import User
from ...settings import get_settings
from .common import (
    absolute_asset_urls,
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
):
    db_blog = require_owned_blog(
        BlogRepository(session).get(job_id),
        current_user,
    )
    credential = resolve_credential(session, current_user.id or 0, "devto")
    content = absolute_asset_urls(
        read_blog_content(db_blog),
        settings.public_api_url,
        db_blog,
    )
    action = "updated" if db_blog.devto_url else "posted"
    url = await publish(
        "devto",
        session,
        db_blog,
        credential,
        content,
        title=db_blog.title,
        existing_url=db_blog.devto_url,
    )
    return {
        "status": "success",
        "message": f"Blog {action} successfully on Dev.to!",
        "url": url,
    }
