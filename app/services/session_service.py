"""Server-side sessions and short-lived access tokens."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Request, Response
from sqlmodel import Session, select

from ..schemas.db_models import AuthSession
from ..settings import get_settings
from .auth_service import create_access_token

settings = get_settings()

ACCESS_COOKIE_NAME = "ag_access"
REFRESH_COOKIE_NAME = "ag_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"
_REFRESH_TOKEN_BYTES = 48


def hash_refresh_token(token: str) -> str:
    return hmac.new(
        settings.secret_key.encode("utf-8"),
        token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(_REFRESH_TOKEN_BYTES)


def create_session(
    db: Session,
    user_id: int,
    request: Optional[Request] = None,
) -> tuple[AuthSession, str]:
    now = datetime.utcnow()
    refresh_token = generate_refresh_token()
    auth_session = AuthSession(
        user_id=user_id,
        refresh_token_hash=hash_refresh_token(refresh_token),
        user_agent=(request.headers.get("user-agent") if request else None),
        ip=(request.client.host if request and request.client else None),
        expires_at=now + timedelta(days=settings.refresh_token_days),
        last_used_at=now,
    )
    if auth_session.user_agent:
        auth_session.user_agent = auth_session.user_agent[:400]
    db.add(auth_session)
    db.commit()
    db.refresh(auth_session)
    return auth_session, refresh_token


def get_active_by_refresh_token(db: Session, token: str | None) -> AuthSession | None:
    if not token:
        return None
    auth_session = db.exec(
        select(AuthSession).where(
            AuthSession.refresh_token_hash == hash_refresh_token(token)
        )
    ).first()
    if not auth_session:
        return None
    if auth_session.revoked_at is not None:
        return None
    if auth_session.expires_at <= datetime.utcnow():
        return None
    return auth_session


def get_session_for_user(
    db: Session,
    session_id: str,
    user_id: int,
) -> AuthSession | None:
    auth_session = db.get(AuthSession, session_id)
    if not auth_session or auth_session.user_id != user_id:
        return None
    return auth_session


def is_active(auth_session: AuthSession | None) -> bool:
    return bool(
        auth_session
        and auth_session.revoked_at is None
        and auth_session.expires_at > datetime.utcnow()
    )


def rotate_session(
    db: Session,
    auth_session: AuthSession,
    *,
    commit: bool = True,
) -> str:
    refresh_token = generate_refresh_token()
    now = datetime.utcnow()
    auth_session.refresh_token_hash = hash_refresh_token(refresh_token)
    auth_session.last_used_at = now
    auth_session.expires_at = now + timedelta(days=settings.refresh_token_days)
    db.add(auth_session)
    if commit:
        db.commit()
        db.refresh(auth_session)
    return refresh_token


def revoke_session(db: Session, auth_session: AuthSession) -> None:
    if auth_session.revoked_at is None:
        auth_session.revoked_at = datetime.utcnow()
        db.add(auth_session)
        db.commit()


def revoke_all_for_user(db: Session, user_id: int, *, commit: bool = True) -> int:
    now = datetime.utcnow()
    sessions = db.exec(
        select(AuthSession).where(
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
        )
    ).all()
    for auth_session in sessions:
        auth_session.revoked_at = now
        db.add(auth_session)
    if sessions and commit:
        db.commit()
    return len(sessions)


def revoke_for_user(db: Session, user_id: int, session_id: str) -> bool:
    auth_session = get_session_for_user(db, session_id, user_id)
    if not auth_session:
        return False
    revoke_session(db, auth_session)
    return True


def list_active_for_user(db: Session, user_id: int) -> list[AuthSession]:
    now = datetime.utcnow()
    return list(
        db.exec(
            select(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
            )
            .order_by(AuthSession.last_used_at.desc())
        ).all()
    )


def issue_access_token(user_id: int, session_id: str) -> str:
    return create_access_token(
        {
            "sub": str(user_id),
            "sid": session_id,
            "type": "access",
        },
        expires_delta=timedelta(minutes=settings.access_token_minutes),
    )


def set_auth_cookies(
    response: Response,
    access_token: str,
    refresh_token: str,
) -> None:
    secure = settings.cookies_secure
    response.set_cookie(
        ACCESS_COOKIE_NAME,
        access_token,
        max_age=settings.access_token_minutes * 60,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
        domain=settings.cookie_domain,
    )
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        httponly=True,
        secure=secure,
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
        domain=settings.cookie_domain,
    )


def clear_auth_cookies(response: Response) -> None:
    for name, path in (
        (ACCESS_COOKIE_NAME, "/"),
        (REFRESH_COOKIE_NAME, REFRESH_COOKIE_PATH),
    ):
        response.delete_cookie(
            name,
            path=path,
            domain=settings.cookie_domain,
            secure=settings.cookies_secure,
            httponly=True,
            samesite="lax",
        )
