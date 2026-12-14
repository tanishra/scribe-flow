"""Framework-free domain entities."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from .jobs import JobStatus, ensure_transition
from .values import Email, JobId, Money, Slug, UserId


@dataclass
class Job:
    job_id: JobId
    user_id: UserId
    topic: str
    tone: str = "Professional"
    status: JobStatus = JobStatus.QUEUED
    attempts: int = 0
    max_attempts: int = 3
    idempotency_key: Optional[str] = None
    error: Optional[str] = None

    def transition_to(self, status: JobStatus) -> JobStatus:
        self.status = ensure_transition(self.status, status)
        return self.status

    def can_retry(self) -> bool:
        return self.attempts < self.max_attempts


@dataclass(frozen=True)
class CreditLedger:
    user_id: UserId
    delta: int
    reason: str
    idempotency_key: str
    ref_type: Optional[str] = None
    ref_id: Optional[str] = None
    created_at: Optional[datetime] = None


@dataclass(frozen=True)
class Publication:
    job_id: JobId
    provider: str
    url: str
    published_at: datetime
    slug: Optional[Slug] = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class UserIdentity:
    user_id: UserId
    email: Email
    display_name: Optional[str] = None
    credits: int = 0
    money_spent: Money = field(default_factory=lambda: Money(0))
