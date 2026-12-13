"""Local content storage with job-scoped paths.

Week 9 replaces the local adapter with object storage. Until then, every blog
and image is stored under the owner and job ID, never under a title or a
model-provided filename.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from uuid import uuid4

OUTPUTS_ROOT = Path("outputs").resolve()
BLOG_ROOT = OUTPUTS_ROOT / "blogs"
IMAGE_ROOT = OUTPUTS_ROOT / "images"
PROFILE_ROOT = OUTPUTS_ROOT / "profiles"


def ensure_dirs() -> None:
    for path in (BLOG_ROOT, IMAGE_ROOT, PROFILE_ROOT):
        path.mkdir(parents=True, exist_ok=True)


def _safe_path(root: Path, *parts: str) -> Path:
    candidate = root.joinpath(*parts).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError("Storage path escapes its root.")
    return candidate


def blog_path(user_id: int, job_id: str) -> Path:
    return _safe_path(BLOG_ROOT, str(user_id), job_id, "blog.md")


def image_path(user_id: int, job_id: str, filename: str) -> Path:
    if not filename or Path(filename).name != filename:
        raise ValueError("Invalid image filename.")
    return _safe_path(IMAGE_ROOT, str(user_id), job_id, filename)


def new_image_filename() -> str:
    return f"{uuid4().hex}.png"


def write_blog(user_id: int, job_id: str, content: str) -> Path:
    path = blog_path(user_id, job_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def read_blog(user_id: int, job_id: str) -> str | None:
    path = blog_path(user_id, job_id)
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8")


def write_image_bytes(user_id: int, job_id: str, filename: str, data: bytes) -> Path:
    path = image_path(user_id, job_id, filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def read_image_bytes(user_id: int, job_id: str, filename: str) -> bytes | None:
    path = image_path(user_id, job_id, filename)
    if not path.exists():
        return None
    return path.read_bytes()


def image_content_type(filename: str) -> str:
    return mimetypes.guess_type(filename)[0] or "application/octet-stream"


def asset_url(job_id: str, filename: str) -> str:
    return f"/api/v1/assets/{job_id}/{filename}"
