"""Storage facade for job-scoped Markdown and image objects.

The local adapter remains the development default. Production can enable an
S3-compatible backend with `USE_OBJECT_STORAGE=true`.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from pathlib import Path
from typing import Optional
from uuid import uuid4

from ..observability.metrics import record_storage_error
from ..ports.storage import StoredObject
from ..services import asset_service
from ..services.logging_service import logger
from ..settings import get_settings

settings = get_settings()

OUTPUTS_ROOT = Path("outputs").resolve()
BLOG_ROOT = OUTPUTS_ROOT / "blogs"
IMAGE_ROOT = OUTPUTS_ROOT / "images"
PROFILE_ROOT = OUTPUTS_ROOT / "profiles"

_CONTENT_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
}

_adapter_override = None


def ensure_dirs() -> None:
    for path in (BLOG_ROOT, IMAGE_ROOT, PROFILE_ROOT):
        path.mkdir(parents=True, exist_ok=True)


def get_adapter():
    if _adapter_override is not None:
        return _adapter_override
    from ..container import get_container

    return get_container().storage


def set_adapter(adapter) -> None:
    """Test hook for an in-memory/shared adapter."""
    global _adapter_override
    _adapter_override = adapter


def reset_adapter() -> None:
    global _adapter_override
    _adapter_override = None


def _adapter_call(operation: str, method, *args, **kwargs):
    try:
        return method(*args, **kwargs)
    except Exception:
        record_storage_error(operation)
        raise


def ready() -> bool:
    """Check that the configured storage backend is reachable."""
    try:
        _adapter_call(
            "healthcheck",
            get_adapter().exists,
            "healthcheck/probe",
        )
        return True
    except Exception as exc:
        logger.error("Storage readiness check failed: %s", exc)
        return False


def _safe_component(value: str, name: str) -> str:
    if (
        not value
        or value in {".", ".."}
        or "/" in value
        or "\\" in value
        or Path(value).name != value
    ):
        raise ValueError(f"Invalid {name}.")
    return value


def _safe_path(root: Path, *parts: str) -> Path:
    candidate = root.joinpath(*parts).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError("Storage path escapes its root.")
    return candidate


def blog_key(user_id: int, job_id: str) -> str:
    return f"blogs/{int(user_id)}/{_safe_component(job_id, 'job id')}/blog.md"


def image_key(user_id: int, job_id: str, filename: str) -> str:
    safe_filename = _safe_component(filename, "image filename")
    return (
        f"images/{int(user_id)}/{_safe_component(job_id, 'job id')}/"
        f"{safe_filename}"
    )


def blog_path(user_id: int, job_id: str) -> Path:
    return _safe_path(BLOG_ROOT, str(user_id), job_id, "blog.md")


def image_path(user_id: int, job_id: str, filename: str) -> Path:
    if not filename or Path(filename).name != filename:
        raise ValueError("Invalid image filename.")
    return _safe_path(IMAGE_ROOT, str(user_id), job_id, filename)


def new_image_filename() -> str:
    return f"{uuid4().hex}.png"


def image_content_type(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in _CONTENT_TYPES:
        raise ValueError("Unsupported asset type.")
    return _CONTENT_TYPES[suffix]


def _record_asset(
    user_id: int,
    job_id: str,
    kind: str,
    filename: str,
    stored: StoredObject,
) -> None:
    from ..database import get_session

    try:
        with next(get_session()) as session:
            asset_service.record_asset(
                session,
                user_id=user_id,
                job_id=job_id,
                kind=kind,
                filename=filename,
                stored=stored,
            )
    except Exception as exc:
        # The object is durable even if metadata repair is needed later.
        logger.error(
            "Could not record asset %s for job %s: %s",
            stored.key,
            job_id,
            exc,
        )


def write_blog(user_id: int, job_id: str, content: str) -> str:
    key = blog_key(user_id, job_id)
    stored = _adapter_call(
        "put_blog",
        get_adapter().put,
        key,
        content.encode("utf-8"),
        _CONTENT_TYPES[".md"],
    )
    _record_asset(user_id, job_id, "blog", "blog.md", stored)
    return key


def read_blog(user_id: int, job_id: str) -> str | None:
    key = blog_key(user_id, job_id)
    data = _adapter_call("read_blog", get_adapter().get, key)
    if data is not None:
        return data.decode("utf-8")
    if settings.storage_dual_read:
        path = blog_path(user_id, job_id)
        if path.exists():
            return path.read_text(encoding="utf-8")
    return None


def delete_blog(user_id: int, job_id: str) -> None:
    _adapter_call(
        "delete_blog",
        get_adapter().delete,
        blog_key(user_id, job_id),
    )


def write_image_bytes(
    user_id: int,
    job_id: str,
    filename: str,
    data: bytes,
) -> str:
    if len(data) > settings.max_asset_bytes:
        raise ValueError("Asset exceeds the maximum size.")
    content_type = image_content_type(filename)
    key = image_key(user_id, job_id, filename)
    stored = _adapter_call(
        "put_image",
        get_adapter().put,
        key,
        data,
        content_type,
    )
    _record_asset(user_id, job_id, "image", filename, stored)
    return key


def read_image_bytes(
    user_id: int,
    job_id: str,
    filename: str,
) -> bytes | None:
    key = image_key(user_id, job_id, filename)
    data = _adapter_call("read_image", get_adapter().get, key)
    if data is not None:
        return data
    if settings.storage_dual_read:
        path = image_path(user_id, job_id, filename)
        if path.exists():
            return path.read_bytes()
    return None


def image_exists(user_id: int, job_id: str, filename: str) -> bool:
    key = image_key(user_id, job_id, filename)
    if _adapter_call("exists_image", get_adapter().exists, key):
        return True
    return settings.storage_dual_read and image_path(
        user_id, job_id, filename
    ).exists()


def delete_image(user_id: int, job_id: str, filename: str) -> None:
    _adapter_call(
        "delete_image",
        get_adapter().delete,
        image_key(user_id, job_id, filename),
    )


def delete_key(key: str) -> None:
    _adapter_call("delete_key", get_adapter().delete, key)


def list_keys(prefix: str = "") -> list[str]:
    return _adapter_call(
        "list_keys",
        get_adapter().list_keys,
        prefix,
    )


def asset_url(job_id: str, filename: str) -> str:
    return f"/api/v1/assets/{job_id}/{filename}"


def _asset_signature(job_id: str, filename: str, expires: int) -> str:
    message = f"{job_id}:{filename}:{expires}".encode("utf-8")
    return hmac.new(
        settings.secret_key.encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()


def signed_asset_url(
    user_id: int,
    job_id: str,
    filename: str,
    *,
    expires_seconds: Optional[int] = None,
) -> str:
    key = image_key(user_id, job_id, filename)
    ttl = expires_seconds or settings.storage_signed_url_seconds
    external = get_adapter().signed_url(key, ttl)
    if external:
        return external

    expires = int(time.time()) + ttl
    signature = _asset_signature(job_id, filename, expires)
    return (
        f"/api/v1/assets/{job_id}/{filename}"
        f"?expires={expires}&signature={signature}"
    )


def verify_asset_signature(
    job_id: str,
    filename: str,
    expires: str | int | None,
    signature: str | None,
) -> bool:
    if not expires or not signature:
        return False
    try:
        expires_int = int(expires)
    except (TypeError, ValueError):
        return False
    if expires_int < int(time.time()):
        return False
    expected = _asset_signature(job_id, filename, expires_int)
    return hmac.compare_digest(expected, signature)


def external_signed_asset_url(
    user_id: int,
    job_id: str,
    filename: str,
    *,
    expires_seconds: Optional[int] = None,
) -> str | None:
    key = image_key(user_id, job_id, filename)
    return get_adapter().signed_url(
        key,
        expires_seconds or settings.storage_signed_url_seconds,
    )


def public_asset_url(key: str) -> str | None:
    return get_adapter().public_url(key)


def put_asset(
    user_id: int,
    job_id: str,
    kind: str,
    filename: str,
    data: bytes,
    content_type: str,
) -> StoredObject:
    if len(data) > settings.max_asset_bytes:
        raise ValueError("Asset exceeds the maximum size.")
    key = (
        blog_key(user_id, job_id)
        if kind == "blog"
        else image_key(user_id, job_id, filename)
    )
    stored = _adapter_call(
        "put_image",
        get_adapter().put,
        key,
        data,
        content_type,
    )
    _record_asset(user_id, job_id, kind, filename, stored)
    return stored
