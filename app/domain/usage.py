"""Usage-recording context for LLM and image calls."""

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass
from typing import Callable, Optional


@dataclass(frozen=True)
class UsageRecord:
    job_id: str
    user_id: int
    provider: str
    model: str
    operation: str
    plan: str = "free"
    input_tokens: int = 0
    output_tokens: int = 0
    image_count: int = 0
    estimated_cost_usd: float = 0.0
    variant: str = "control"


UsageSink = Callable[[UsageRecord], None]


@dataclass(frozen=True)
class UsageContext:
    job_id: str
    user_id: int
    variant: str
    plan: str
    sink: UsageSink


_current: ContextVar[Optional[UsageContext]] = ContextVar(
    "usage_context",
    default=None,
)


def bind_usage(
    job_id: str,
    user_id: int,
    sink: UsageSink,
    *,
    variant: str = "control",
    plan: str = "free",
) -> Token:
    return _current.set(
        UsageContext(
            job_id=job_id,
            user_id=user_id,
            variant=variant,
            plan=plan,
            sink=sink,
        )
    )


def reset_usage(token: Token) -> None:
    _current.reset(token)


def record_usage(
    *,
    provider: str,
    model: str,
    operation: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    image_count: int = 0,
    estimated_cost_usd: float = 0.0,
) -> None:
    context = _current.get()
    if context is None:
        return
    context.sink(
        UsageRecord(
            job_id=context.job_id,
            user_id=context.user_id,
            provider=provider,
            model=model,
            operation=operation,
            plan=context.plan,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            image_count=image_count,
            estimated_cost_usd=estimated_cost_usd,
            variant=context.variant,
        )
    )
