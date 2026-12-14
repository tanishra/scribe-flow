"""Feedback repository."""

from __future__ import annotations

from sqlalchemy import func
from sqlmodel import select

from ..schemas.db_models import Feedback
from .base import Repository


class FeedbackRepository(Repository):
    def list_newest(self) -> list[Feedback]:
        return list(
            self.session.exec(
                select(Feedback).order_by(Feedback.created_at.desc())
            ).all()
        )

    def count(self) -> int:
        return int(
            self.session.exec(select(func.count(Feedback.id))).one() or 0
        )
