"""Application-level result shapes independent of HTTP and ORM models."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class GenerateBlogResult:
    job_id: str
    status: str
    stream_token: str


@dataclass(frozen=True)
class JobStatusView:
    job_id: str
    status: str
    job_status: str
    attempts: int
    max_attempts: int
    next_retry_at: Optional[str]
    blog_title: str
    download_url: Optional[str]
    images: list[Any]
    plan: Any
    evidence: list[Any]
    error: Optional[str]
    meta_description: Optional[str]
    keywords: Optional[str]
    tone: Optional[str]
    thoughts: list[Any]
    intermediate_content: str
    is_public: bool
    share_url: Optional[str]
    slug: Optional[str] = None
    quality: Optional[dict[str, Any]] = None


@dataclass(frozen=True)
class ShareResult:
    is_public: bool
    share_url: Optional[str] = None


@dataclass(frozen=True)
class PaymentOrderView:
    order_id: str
    amount: int
    currency: str
    key: Optional[str]
    plan: str
    credits: int
    name: str


@dataclass(frozen=True)
class PublishResult:
    provider: str
    url: str | None
    status: str = "published"
    publication_id: int = 0


@dataclass(frozen=True)
class AdminStats:
    total_users: int
    total_blogs: int
    total_feedback: int
    devto_published: int
    hashnode_published: int
    medium_published: int
    linkedin_published: int
    total_revenue: float


@dataclass(frozen=True)
class VerificationResult:
    order_id: str
    payment_id: str
    already_processed: bool
    credits: int
