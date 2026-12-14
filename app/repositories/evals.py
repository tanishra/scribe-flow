"""Eval run repository."""

from __future__ import annotations

from sqlmodel import select

from ..schemas.db_models import EvalRun
from .base import Repository


class EvalRepository(Repository):
    def add(self, run: EvalRun) -> EvalRun:
        self.session.add(run)
        return run

    def list_for_run(self, run_id: str) -> list[EvalRun]:
        return list(
            self.session.exec(
                select(EvalRun)
                .where(EvalRun.run_id == run_id)
                .order_by(EvalRun.topic_id)
            ).all()
        )

    def list_recent(self, limit: int = 200) -> list[EvalRun]:
        return list(
            self.session.exec(
                select(EvalRun)
                .order_by(EvalRun.created_at.desc())
                .limit(limit)
            ).all()
        )

    def latest_run_id(self) -> str | None:
        row = self.session.exec(
            select(EvalRun.run_id).order_by(EvalRun.created_at.desc())
        ).first()
        return row
