"""SaveDraft use case."""

from __future__ import annotations

from ...schemas.db_models import Blog
from ...services import storage_service


class SaveDraft:
    def execute(self, blog: Blog, content: str) -> None:
        storage_service.write_blog(blog.user_id, blog.job_id, content)
