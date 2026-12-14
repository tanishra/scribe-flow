from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import Index, UniqueConstraint
from sqlmodel import Field, SQLModel

from ..utils.time import UTCDateTime, utcnow


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: Optional[str] = Field(default=None, index=True, unique=True)
    google_id: Optional[str] = Field(default=None, index=True, unique=True)
    full_name: Optional[str] = Field(default=None)
    
    gender: Optional[str] = Field(default=None)
    profession: Optional[str] = Field(default=None)
    source: Optional[str] = Field(default=None) 
    bio: Optional[str] = Field(default=None)
    profile_image: Optional[str] = Field(default=None)
    
    onboarding_completed: bool = Field(default=False)
    is_admin: bool = Field(default=False)
    
    is_active: bool = Field(default=True)
    # Cached read model. Mutate only through CreditService/credit_ledger.
    credits_left: int = Field(default=3)
    is_premium: bool = Field(default=False)
    
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class AuthSession(SQLModel, table=True):
    """A server-side session backing one browser or API client."""

    __tablename__ = "sessions"

    id: str = Field(default_factory=lambda: uuid4().hex, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    refresh_token_hash: str = Field(index=True, unique=True)
    user_agent: Optional[str] = Field(default=None)
    ip: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    expires_at: datetime = Field(sa_type=UTCDateTime)
    revoked_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    last_used_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class IntegrationCredential(SQLModel, table=True):
    """Encrypted provider credential plus non-secret provider configuration."""

    __tablename__ = "integration_credentials"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "provider",
            name="uq_integration_credentials_user_provider",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    provider: str = Field(index=True)
    encrypted_secret: str
    masked_hint: Optional[str] = Field(default=None)
    key_version: str = "v1"
    scopes: Optional[str] = Field(default=None)
    config_json: str = Field(default="{}")
    expires_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    refresh_token_encrypted: Optional[str] = Field(default=None)
    last_used_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    status: str = Field(default="active")
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class Asset(SQLModel, table=True):
    """Metadata for a Markdown or image object in the storage backend."""

    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("object_key", name="uq_assets_object_key"),
        Index("ix_assets_job_kind", "job_id", "kind"),
        Index("ix_assets_user_created", "user_id", "created_at"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    job_id: str = Field(index=True)
    kind: str = Field(index=True)  # blog | image
    filename: str
    object_key: str
    content_type: str
    size: int
    checksum: str
    visibility: str = Field(default="private", index=True)
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class CreditLedger(SQLModel, table=True):
    """Immutable record of every credit change."""

    __tablename__ = "credit_ledger"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_credit_ledger_idempotency"),
        Index("ix_credit_ledger_user_created", "user_id", "created_at"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    delta: int
    reason: str = Field(index=True)
    ref_type: Optional[str] = Field(default=None)
    ref_id: Optional[str] = Field(default=None)
    idempotency_key: str
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class CreditHold(SQLModel, table=True):
    """A credit reserved for one job until it is captured or released."""

    __tablename__ = "credit_holds"
    __table_args__ = (
        UniqueConstraint("job_id", name="uq_credit_holds_job_id"),
        Index("ix_credit_holds_user_status", "user_id", "status"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    job_id: str
    amount: int = Field(default=1)
    status: str = Field(default="held", index=True)
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    captured_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    released_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)


class AuditLog(SQLModel, table=True):
    """Append-only record of sensitive user and admin actions."""

    __tablename__ = "audit_log"

    id: Optional[int] = Field(default=None, primary_key=True)
    actor_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    action: str = Field(index=True)
    target_type: Optional[str] = Field(default=None)
    target_id: Optional[str] = Field(default=None)
    metadata_json: str = Field(default="{}")
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)

class Job(SQLModel, table=True):
    """Durable generation job consumed by a separate worker process."""

    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_jobs_user_idempotency",
        ),
        Index("ix_jobs_status_heartbeat_at", "status", "heartbeat_at"),
    )

    job_id: str = Field(primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    status: str = Field(default="queued", index=True)
    topic: str
    tone: str = Field(default="Professional")
    mode: str = Field(default="blog")
    idempotency_key: Optional[str] = Field(default=None, index=True)
    attempts: int = Field(default=0)
    max_attempts: int = Field(default=3)
    locked_by: Optional[str] = Field(default=None)
    locked_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    heartbeat_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    timeout_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    next_retry_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    error: Optional[str] = Field(default=None)
    credit_refunded: bool = Field(default=False)
    cancel_requested_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class JobEvent(SQLModel, table=True):
    """Append-only progress log used by polling and resumable SSE."""

    __tablename__ = "job_events"
    __table_args__ = (
        UniqueConstraint("job_id", "seq", name="uq_job_events_job_id_seq"),
        Index("ix_job_events_job_id_seq", "job_id", "seq"),
        Index("ix_job_events_created_at", "created_at"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    # No FK so legacy in-process jobs can log events before a Job row exists.
    job_id: str
    seq: int
    type: str
    payload_json: str = Field(default="{}")
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class Blog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: str = Field(index=True, unique=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    topic: str
    title: Optional[str] = None
    tone: Optional[str] = Field(default="Professional")
    
    status: str = Field(default="queued", index=True)
    download_url: Optional[str] = None
    is_public: bool = Field(default=False)
    shared_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    
    plan_json: Optional[str] = Field(default=None)
    evidence_json: Optional[str] = Field(default=None)
    images_json: Optional[str] = Field(default=None)
    thoughts_json: Optional[str] = Field(default="[]")
    intermediate_content: Optional[str] = Field(default="")
    
    # SEO and quality
    meta_description: Optional[str] = Field(default=None)
    keywords: Optional[str] = Field(default=None)
    slug: Optional[str] = Field(default=None, index=True)
    seo_json: Optional[str] = Field(default=None)
    quality_json: Optional[str] = Field(default=None)
    
    # Publishing
    devto_url: Optional[str] = Field(default=None)
    hashnode_url: Optional[str] = Field(default=None) # NEW
    medium_url: Optional[str] = Field(default=None) # NEW
    linkedin_url: Optional[str] = Field(default=None)
    
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime, index=True)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class Publication(SQLModel, table=True):
    """Durable publishing intent and provider result."""

    __tablename__ = "publications"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_publications_idempotency"),
        Index("ix_publications_job_platform", "job_id", "platform"),
        Index("ix_publications_status_next", "status", "next_attempt_at"),
        Index("ix_publications_user_created", "user_id", "created_at"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    blog_id: int = Field(foreign_key="blog.id", index=True)
    job_id: str = Field(index=True)
    platform: str = Field(index=True)
    status: str = Field(default="pending", index=True)
    idempotency_key: str
    content_version: str
    external_url: Optional[str] = None
    attempts: int = 0
    max_attempts: int = 5
    last_error: Optional[str] = None
    response_json: Optional[str] = None
    scheduled_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    next_attempt_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    locked_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    locked_by: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class UsageEvent(SQLModel, table=True):
    """One provider call or image generation, for cost accounting."""

    __tablename__ = "usage_events"
    __table_args__ = (
        Index("ix_usage_events_user_created", "user_id", "created_at"),
        Index("ix_usage_events_job_operation", "job_id", "operation"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: str = Field(index=True)
    user_id: int = Field(index=True)
    provider: str
    model: str
    operation: str
    plan: str = Field(default="free", index=True)
    input_tokens: int = 0
    output_tokens: int = 0
    image_count: int = 0
    estimated_cost_usd: float = 0.0
    variant: str = Field(default="control", index=True)
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class EvalRun(SQLModel, table=True):
    """One golden-set case result."""

    __tablename__ = "eval_runs"
    __table_args__ = (
        Index("ix_eval_runs_run_topic", "run_id", "topic_id"),
        Index("ix_eval_runs_created", "created_at"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: str = Field(index=True)
    topic_id: str = Field(index=True)
    mode: str = "closed_book"
    prompt_version: str = "v1"
    model: str = ""
    variant: str = "control"
    status: str = "completed"
    metrics_json: str = "{}"
    judge_score: float = 0.0
    latency_ms: int = 0
    cost_usd: float = 0.0
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class Transaction(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    plan: str
    amount: int  # in paise
    credits_added: int
    razorpay_order_id: str = Field(index=True)
    razorpay_payment_id: str = Field(index=True, unique=True)
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class PaymentOrder(SQLModel, table=True):
    """Server-side record of a Razorpay order and the plan it represents."""

    __tablename__ = "payment_orders"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    plan: str
    amount: int  # in paise
    currency: str = "INR"
    credits: int
    provider_order_id: str = Field(index=True, unique=True)
    provider_payment_id: Optional[str] = Field(default=None, index=True)
    status: str = "created"  # created | paid | failed | expired
    receipt: Optional[str] = None
    expires_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class PaymentEvent(SQLModel, table=True):
    """Idempotency log for Razorpay webhooks."""

    __tablename__ = "payment_events"

    id: Optional[int] = Field(default=None, primary_key=True)
    provider_event_id: str = Field(index=True, unique=True)
    event_type: str
    payload_json: str
    status: str = "processed"  # processed | ignored | failed
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    processed_at: Optional[datetime] = Field(default=None, sa_type=UTCDateTime)

class Feedback(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    email: str
    subject: str
    message: str
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)

class OTP(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    identifier: str = Field(index=True)
    code: str  # HMAC hash, never the plaintext code
    attempts: int = 0
    send_count: int = 1
    window_started_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    expires_at: datetime = Field(sa_type=UTCDateTime)
    is_verified: bool = Field(default=False)
