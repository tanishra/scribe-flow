"""Prepare article Markdown for an external platform."""

from __future__ import annotations

import re

from sqlmodel import Session

from ..repositories.assets import AssetRepository
from ..schemas.db_models import Blog
from ..services import storage_service
from ..settings import Settings, get_settings

_ASSET_PATH_RE = re.compile(r"/api/v1/assets/([A-Za-z0-9._-]+)/([^)\s\"']+)")


def prepare_content(
    content: str,
    blog: Blog,
    session: Session | None = None,
    *,
    settings: Settings | None = None,
    backend_url: str | None = None,
) -> str:
    """Rewrite protected asset links for external publishing.

    A configured CDN is preferred. Without one, a 7-day signed URL is used.
    Publishing is an explicit public action, so CDN-backed assets are marked
    public for that job.
    """
    settings = settings or get_settings()
    base_url = (backend_url or settings.public_api_url).rstrip("/")

    def replace(match: re.Match) -> str:
        job_id, raw_filename = match.group(1), match.group(2)
        filename = raw_filename.split("?", 1)[0]
        try:
            key = storage_service.image_key(blog.user_id, job_id, filename)
            public = storage_service.public_asset_url(key)
        except ValueError:
            public = None
        if public:
            if session is not None:
                asset = AssetRepository(session).get(
                    job_id,
                    filename,
                    kind="image",
                )
                if asset:
                    asset.visibility = "public"
                    session.add(asset)
            return public
        try:
            signed = storage_service.signed_asset_url(
                blog.user_id,
                job_id,
                filename,
                expires_seconds=7 * 24 * 60 * 60,
            )
        except ValueError:
            signed = None
        if signed:
            return signed if signed.startswith("http") else f"{base_url}{signed}"
        return f"{base_url}{match.group(0)}"

    return _ASSET_PATH_RE.sub(replace, content)
