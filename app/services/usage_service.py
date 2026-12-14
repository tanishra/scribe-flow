"""Persist usage events without breaking generation on accounting failures."""

from __future__ import annotations

from ..database import get_session
from ..domain.usage import UsageRecord
from ..observability.metrics import record_usage_cost
from ..repositories.usage import UsageRepository
from ..repositories.users import UserRepository
from ..schemas.db_models import UsageEvent
from .logging_service import logger


def plan_for_user(user_id: int) -> str:
    try:
        with next(get_session()) as session:
            user = UserRepository(session).get(user_id)
            return "premium" if user and user.is_premium else "free"
    except Exception:
        return "unknown"


def record(record: UsageRecord) -> None:
    record_usage_cost(
        record.provider,
        record.model,
        record.operation,
        record.estimated_cost_usd,
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
    )
    try:
        with next(get_session()) as session:
            UsageRepository(session).add(
                UsageEvent(
                    job_id=record.job_id,
                    user_id=record.user_id,
                    provider=record.provider,
                    model=record.model,
                    operation=record.operation,
                    plan=record.plan,
                    input_tokens=record.input_tokens,
                    output_tokens=record.output_tokens,
                    image_count=record.image_count,
                    estimated_cost_usd=record.estimated_cost_usd,
                    variant=record.variant,
                )
            )
            session.commit()
    except Exception as exc:
        logger.error("Could not record usage for job %s: %s", record.job_id, exc)
