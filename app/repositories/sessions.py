"""Server-side session repository."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import select

from ..schemas.db_models import AuthSession
from ..utils.time import utcnow
from .base import Repository


class SessionRepository(Repository):
    def add(self, auth_session: AuthSession) -> AuthSession:
        self.session.add(auth_session)
        return auth_session

    def get(self, session_id: str) -> AuthSession | None:
        return self.session.get(AuthSession, session_id)

    def get_by_refresh_hash(self, token_hash: str) -> AuthSession | None:
        return self.session.exec(
            select(AuthSession).where(
                AuthSession.refresh_token_hash == token_hash
            )
        ).first()

    def list_active_for_user(
        self,
        user_id: int,
        *,
        now: datetime | None = None,
    ) -> list[AuthSession]:
        moment = now or utcnow()
        return list(
            self.session.exec(
                select(AuthSession)
                .where(
                    AuthSession.user_id == user_id,
                    AuthSession.revoked_at.is_(None),
                    AuthSession.expires_at > moment,
                )
                .order_by(AuthSession.last_used_at.desc())
            ).all()
        )

    def list_revocable_for_user(self, user_id: int) -> list[AuthSession]:
        return list(
            self.session.exec(
                select(AuthSession).where(
                    AuthSession.user_id == user_id,
                    AuthSession.revoked_at.is_(None),
                )
            ).all()
        )
