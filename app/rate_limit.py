"""Shared rate limiter with user-aware keys."""

from __future__ import annotations

from fastapi import Request
from slowapi import Limiter

from .services.auth_service import decode_access_token
from .settings import get_settings

settings = get_settings()


def rate_limit_key(request: Request) -> str:
    """Prefer the authenticated user; fall back to the trusted peer address."""
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        payload = decode_access_token(authorization.removeprefix("Bearer ").strip())
        if payload and payload.get("sub"):
            return f"user:{payload['sub']}"

    # Uvicorn is configured to trust only the local reverse proxy, so this is
    # the real client address rather than an arbitrary X-Forwarded-For value.
    host = request.client.host if request.client else "unknown"
    return f"ip:{host}"


limiter = Limiter(
    key_func=rate_limit_key,
    storage_uri=settings.redis_url or "memory://",
)
