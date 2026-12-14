"""One-time-password repository."""

from __future__ import annotations

from sqlmodel import select

from ..schemas.db_models import OTP
from .base import Repository


class OtpRepository(Repository):
    def get(self, identifier: str) -> OTP | None:
        return self.session.exec(
            select(OTP).where(OTP.identifier == identifier)
        ).first()

    def add(self, entry: OTP) -> OTP:
        self.session.add(entry)
        return entry

    def delete(self, entry: OTP) -> None:
        self.session.delete(entry)
