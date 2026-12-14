"""User aggregate repository."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import func
from sqlmodel import select

from ..schemas.db_models import User
from .base import Repository


class UserRepository(Repository):
    def get(self, user_id: int) -> User | None:
        return self.session.get(User, user_id)

    def get_for_update(self, user_id: int) -> User | None:
        return self.session.exec(
            select(User).where(User.id == user_id).with_for_update()
        ).first()

    def get_by_email(self, email: str) -> User | None:
        return self.session.exec(
            select(User).where(User.email == email)
        ).first()

    def get_by_google_id(self, google_id: str) -> User | None:
        return self.session.exec(
            select(User).where(User.google_id == google_id)
        ).first()

    def add(self, user: User) -> User:
        self.session.add(user)
        return user

    def list_newest(self) -> list[User]:
        return list(
            self.session.exec(
                select(User).order_by(User.created_at.desc())
            ).all()
        )

    def count(self) -> int:
        return int(self.session.exec(select(func.count(User.id))).one() or 0)

    def count_created_before(self, moment: datetime) -> int:
        return int(
            self.session.exec(
                select(func.count(User.id)).where(User.created_at < moment)
            ).one()
            or 0
        )

    def count_created_between(self, start: datetime, end: datetime) -> int:
        return int(
            self.session.exec(
                select(func.count(User.id)).where(
                    User.created_at >= start,
                    User.created_at < end,
                )
            ).one()
            or 0
        )

    def find_optional(self, email: Optional[str]) -> User | None:
        if not email:
            return None
        return self.get_by_email(email)
