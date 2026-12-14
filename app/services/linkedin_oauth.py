"""Minimal LinkedIn OAuth 2.0 authorization-code support."""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
from datetime import timedelta
from typing import Optional
from urllib.parse import urlencode

import httpx

from ..settings import get_settings
from ..utils.time import utcnow

_STATE_TTL_SECONDS = 10 * 60


def _sign(payload: str) -> str:
    settings = get_settings()
    return hmac.new(
        settings.secret_key.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def build_state(user_id: int) -> str:
    payload = f"{user_id}:{int(time.time())}"
    raw = f"{payload}:{_sign(payload)}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def verify_state(state: str) -> Optional[int]:
    try:
        raw = base64.urlsafe_b64decode(state.encode("ascii")).decode("utf-8")
        user_id, issued_at, signature = raw.split(":", 2)
        payload = f"{user_id}:{issued_at}"
        if not hmac.compare_digest(signature, _sign(payload)):
            return None
        if int(time.time()) - int(issued_at) > _STATE_TTL_SECONDS:
            return None
        return int(user_id)
    except Exception:
        return None


def authorize_url(state: str) -> str:
    settings = get_settings()
    if not settings.linkedin_client_id or not settings.linkedin_redirect_uri:
        raise RuntimeError("LinkedIn OAuth is not configured.")
    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.linkedin_client_id,
            "redirect_uri": settings.linkedin_redirect_uri,
            "state": state,
            "scope": "openid profile w_member_social",
        }
    )
    return f"https://www.linkedin.com/oauth/v2/authorization?{query}"


async def exchange_code(code: str) -> dict:
    settings = get_settings()
    if (
        not settings.linkedin_client_id
        or not settings.linkedin_client_secret
        or not settings.linkedin_redirect_uri
    ):
        raise RuntimeError("LinkedIn OAuth is not configured.")
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            "https://www.linkedin.com/oauth/v2/accessToken",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": settings.linkedin_client_id,
                "client_secret": settings.linkedin_client_secret,
                "redirect_uri": settings.linkedin_redirect_uri,
            },
        )
    if response.status_code != 200:
        raise RuntimeError(
            f"LinkedIn token exchange failed: {response.status_code} {response.text}"
        )
    return response.json()


def expiry_from_payload(payload: dict):
    expires_in = int(payload.get("expires_in") or 0)
    return utcnow() + timedelta(seconds=expires_in) if expires_in else None
