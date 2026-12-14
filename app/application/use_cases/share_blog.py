"""ShareBlog use case."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import Session

from ...repositories.unit_of_work import UnitOfWork
from ...schemas.db_models import Blog
from ...settings import get_settings
from ..dto import ShareResult


class ShareBlog:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.settings = get_settings()

    def execute(self, blog: Blog, *, shared: bool) -> ShareResult:
        uow = UnitOfWork.from_session(self.session)
        blog.is_public = shared
        blog.shared_at = datetime.utcnow() if shared else None
        uow.blogs.add(blog)
        uow.assets.set_visibility(
            blog.job_id,
            "public" if shared else "private",
        )
        uow.commit()
        return ShareResult(
            is_public=shared,
            share_url=self.settings.share_url(blog.job_id) if shared else None,
        )
