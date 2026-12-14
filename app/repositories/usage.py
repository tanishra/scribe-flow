"""Usage/cost event repository."""

from __future__ import annotations

from sqlalchemy import func
from sqlmodel import select

from ..schemas.db_models import UsageEvent
from .base import Repository


class UsageRepository(Repository):
    def add(self, event: UsageEvent) -> UsageEvent:
        self.session.add(event)
        return event

    def list_recent(self, limit: int = 100) -> list[UsageEvent]:
        return list(
            self.session.exec(
                select(UsageEvent)
                .order_by(UsageEvent.created_at.desc())
                .limit(limit)
            ).all()
        )

    def list_for_job(self, job_id: str) -> list[UsageEvent]:
        return list(
            self.session.exec(
                select(UsageEvent).where(UsageEvent.job_id == job_id)
            ).all()
        )

    def total_cost(
        self,
        *,
        job_id: str | None = None,
        user_id: int | None = None,
    ) -> float:
        statement = select(func.sum(UsageEvent.estimated_cost_usd))
        if job_id:
            statement = statement.where(UsageEvent.job_id == job_id)
        if user_id:
            statement = statement.where(UsageEvent.user_id == user_id)
        return float(self.session.exec(statement).one() or 0.0)

    def totals_by_model(self) -> list[tuple[str, str, int, int, float]]:
        rows = self.session.exec(
            select(
                UsageEvent.provider,
                UsageEvent.model,
                func.sum(UsageEvent.input_tokens),
                func.sum(UsageEvent.output_tokens),
                func.sum(UsageEvent.estimated_cost_usd),
            ).group_by(UsageEvent.provider, UsageEvent.model)
        ).all()
        return [
            (
                provider,
                model,
                int(input_tokens or 0),
                int(output_tokens or 0),
                float(cost or 0.0),
            )
            for provider, model, input_tokens, output_tokens, cost in rows
        ]

    def totals_by_plan(self) -> list[tuple[str, float]]:
        rows = self.session.exec(
            select(
                UsageEvent.plan,
                func.sum(UsageEvent.estimated_cost_usd),
            ).group_by(UsageEvent.plan)
        ).all()
        return [(str(plan), float(cost or 0.0)) for plan, cost in rows]

    def totals_by_user(self, limit: int = 20) -> list[tuple[int, float]]:
        rows = self.session.exec(
            select(
                UsageEvent.user_id,
                func.sum(UsageEvent.estimated_cost_usd),
            )
            .group_by(UsageEvent.user_id)
            .order_by(func.sum(UsageEvent.estimated_cost_usd).desc())
            .limit(limit)
        ).all()
        return [(int(user_id), float(cost or 0.0)) for user_id, cost in rows]
