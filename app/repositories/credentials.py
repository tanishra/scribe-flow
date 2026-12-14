"""Integration credential repository."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import select

from ..schemas.db_models import IntegrationCredential
from .base import Repository


class CredentialRepository(Repository):
    def get(
        self,
        user_id: int,
        provider: str,
    ) -> IntegrationCredential | None:
        return self.session.exec(
            select(IntegrationCredential).where(
                IntegrationCredential.user_id == user_id,
                IntegrationCredential.provider == provider,
            )
        ).first()

    def list_for_user(self, user_id: int) -> list[IntegrationCredential]:
        return list(
            self.session.exec(
                select(IntegrationCredential).where(
                    IntegrationCredential.user_id == user_id
                )
            ).all()
        )

    def add(self, credential: IntegrationCredential) -> IntegrationCredential:
        self.session.add(credential)
        return credential

    def list_expiring(
        self,
        provider: str,
        before: datetime,
    ) -> list[IntegrationCredential]:
        return list(
            self.session.exec(
                select(IntegrationCredential).where(
                    IntegrationCredential.provider == provider,
                    IntegrationCredential.status == "active",
                    IntegrationCredential.expires_at.is_not(None),
                    IntegrationCredential.expires_at <= before,
                )
            ).all()
        )
