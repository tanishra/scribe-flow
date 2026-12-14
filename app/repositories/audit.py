"""Append-only audit repository."""

from __future__ import annotations

from sqlmodel import select

from ..schemas.db_models import AuditLog
from .base import Repository


class AuditRepository(Repository):
    def add(self, entry: AuditLog) -> AuditLog:
        self.session.add(entry)
        return entry

    def list_entries(
        self,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditLog]:
        return list(
            self.session.exec(
                select(AuditLog)
                .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
                .offset(offset)
                .limit(limit)
            ).all()
        )
