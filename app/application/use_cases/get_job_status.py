"""GetJobStatus use case."""

from __future__ import annotations

import json

from sqlmodel import Session

from ...schemas.db_models import Blog
from ...services import job_service
from ...settings import get_settings
from ..dto import JobStatusView


class GetJobStatus:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.settings = get_settings()

    def execute(self, blog: Blog) -> JobStatusView:
        job = job_service.get_job(self.session, blog.job_id)
        return JobStatusView(
            job_id=blog.job_id,
            status=blog.status,
            job_status=job.status if job else blog.status,
            attempts=job.attempts if job else 0,
            max_attempts=job.max_attempts if job else 0,
            next_retry_at=(
                job.next_retry_at.isoformat()
                if job and job.next_retry_at
                else None
            ),
            blog_title=blog.title or blog.topic,
            download_url=blog.download_url,
            images=json.loads(blog.images_json) if blog.images_json else [],
            plan=json.loads(blog.plan_json) if blog.plan_json else None,
            evidence=(
                json.loads(blog.evidence_json) if blog.evidence_json else []
            ),
            error=blog.error or (job.error if job else None),
            meta_description=blog.meta_description,
            keywords=blog.keywords,
            tone=blog.tone,
            thoughts=(
                json.loads(blog.thoughts_json) if blog.thoughts_json else []
            ),
            intermediate_content=blog.intermediate_content or "",
            is_public=blog.is_public,
            share_url=(
                self.settings.share_url(blog.job_id) if blog.is_public else None
            ),
            slug=blog.slug,
            quality=(
                json.loads(blog.quality_json) if blog.quality_json else None
            ),
        )
