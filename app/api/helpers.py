"""HTTP helpers shared by the core API routes."""

from __future__ import annotations

from sqlmodel import Session

from ..repositories.blogs import BlogRepository
from ..schemas.db_models import Blog


def get_blog(session: Session, job_id: str) -> Blog | None:
    return BlogRepository(session).get(job_id)
