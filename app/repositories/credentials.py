"""Integration credential repository."""

from __future__ import annotations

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
