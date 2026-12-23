"""Typed application settings.

All environment-dependent configuration should flow through this module.
Importing it never performs I/O beyond reading ``.env``; call ``get_settings()``
when you need validated values.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "staging", "production", "test"]

_INSECURE_SECRETS = {
    "",
    "change-me-to-a-long-random-string",
    "dev-only-insecure-secret-change-me",
    "SUPER_SECRET_KEY_PLEASE_CHANGE",
}

_PRODUCTION_REQUIRED = (
    "secret_key",
    "encryption_key",
    "database_url",
    "google_client_id",
    "openai_api_key",
    "public_app_url",
    "public_api_url",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    environment: Environment = "development"
    app_version: str = "dev"
    log_level: str = "INFO"
    log_json: bool = True
    log_file_enabled: bool = True
    secret_key: str = Field(default="dev-only-insecure-secret-change-me")
    encryption_key: str | None = None

    # Database and cache
    database_url: str = "sqlite:///database.db"
    redis_url: str | None = None

    # Public URLs
    public_app_url: str = "http://localhost:5173"
    public_api_url: str = "http://localhost:8000"
    cdn_base_url: str = ""

    # Object storage (S3-compatible: AWS S3, Cloudflare R2, Supabase Storage)
    use_object_storage: bool = False
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None
    s3_region: str = "auto"
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_force_path_style: bool = False
    storage_signed_url_seconds: int = 15 * 60
    storage_dual_read: bool = True
    asset_retention_days: int = 30
    max_asset_bytes: int = 25 * 1024 * 1024

    # Auth / sessions
    google_client_id: str | None = None
    allowed_origins: str = "http://localhost:5173,http://localhost:3000"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    cookie_domain: str | None = None
    cookie_secure: bool | None = None

    # Credential encryption key ring
    encryption_key_version: str = "v1"
    encryption_key_previous: str | None = None
    encryption_key_previous_version: str = "v0"

    # AI providers
    openai_api_key: str | None = None
    # Optional OpenAI-compatible endpoint (e.g. Gemini's OpenAI compatibility layer).
    openai_base_url: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_cheap_model: str = "gpt-4o-mini"
    openai_fallback_model: str = "gpt-4.1-mini"
    openai_ab_model: str | None = None
    enable_model_ab: bool = False
    image_model: str = "gemini-2.5-flash-image"
    image_cost_usd: float = 0.04
    moderation_model: str = "omni-moderation-latest"
    job_image_budget: int = 3
    originality_threshold: float = 0.5
    google_api_key: str | None = None
    tavily_api_key: str | None = None

    # Graph productionization
    prompt_version: str = "v1"
    enable_outline_approval: bool = False
    enable_react_research: bool = False
    react_max_steps: int = 5
    react_timeout_seconds: int = 30
    graph_node_retry_attempts: int = 2
    graph_node_retry_initial_seconds: float = 0.5
    graph_node_retry_max_seconds: float = 8.0
    graph_node_timeout_seconds: float = 120.0
    job_token_budget: int = 120000
    job_cost_budget_usd: float = 2.0
    node_token_budget: int = 30000
    llm_input_cost_per_1k: float = 0.00015
    llm_output_cost_per_1k: float = 0.0006
    checkpoint_retention_days: int = 14
    graph_writer_timeout_seconds: int = 900

    # Content quality
    enable_editor_pass: bool = True
    editor_max_repairs: int = 2
    editor_word_tolerance: float = 0.15
    citation_coverage_target: float = 0.9
    enable_url_liveness_check: bool = True
    url_check_timeout_seconds: float = 3.0
    quality_duplication_threshold: float = 0.2
    enforce_citation_gate: bool = True

    # Publishing
    publish_async: bool = False
    publish_max_attempts: int = 5
    publish_retry_base_seconds: int = 30
    publish_retry_max_seconds: int = 3600

    # Email
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    support_email: str | None = None

    # Request limits
    max_request_bytes: int = 10 * 1024 * 1024

    # Durable jobs and workers
    use_durable_jobs: bool = False
    job_queue_name: str = "authograph-jobs"
    job_max_attempts: int = 3
    job_timeout_seconds: int = 20 * 60
    job_heartbeat_seconds: int = 15
    job_stale_seconds: int = 2 * 60
    job_retry_base_seconds: int = 10
    job_retry_max_seconds: int = 5 * 60
    job_shutdown_grace_seconds: int = 60
    job_recovery_seconds: int = 30
    job_event_retention_days: int = 14
    worker_max_jobs: int = 2

    # Payments
    razorpay_key_id: str | None = None
    razorpay_key_secret: str | None = None
    razorpay_webhook_secret: str | None = None

    # LinkedIn OAuth
    linkedin_client_id: str | None = None
    linkedin_client_secret: str | None = None
    linkedin_redirect_uri: str | None = None

    # Observability
    metrics_enabled: bool = True
    metrics_token: str | None = None
    sentry_dsn: str | None = None
    sentry_traces_sample_rate: float = 0.05
    otel_exporter_otlp_endpoint: str | None = None
    otel_exporter_otlp_headers: str | None = None
    otel_traces_sample_ratio: float = 1.0
    langsmith_tracing: bool = False
    langsmith_endpoint: str = "https://api.smith.langchain.com"
    langsmith_api_key: str | None = None
    langsmith_project: str = "AuthoGraph-AI"

    @field_validator("cookie_domain", mode="before")
    @classmethod
    def _empty_cookie_domain(cls, value):
        return value or None

    @field_validator("database_url")
    @classmethod
    def _normalise_database_url(cls, value: str) -> str:
        # Many platforms provide postgres:// but SQLAlchemy expects postgresql://
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql://", 1)
        return value

    @model_validator(mode="after")
    def _validate_environment(self) -> "Settings":
        if self.environment in {"staging", "production"}:
            missing = [
                name for name in _PRODUCTION_REQUIRED if not getattr(self, name, None)
            ]
            if missing:
                raise ValueError(
                    "Missing required settings for "
                    f"{self.environment}: {', '.join(sorted(missing))}"
                )
            if self.secret_key in _INSECURE_SECRETS or len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be a real random value of at least 32 characters")
            if self.database_url.startswith("sqlite"):
                raise ValueError("DATABASE_URL must be PostgreSQL in staging and production")
            if self.environment == "production":
                if not self.public_app_url.startswith("https://"):
                    raise ValueError("PUBLIC_APP_URL must use HTTPS in production")
                if not self.public_api_url.startswith("https://"):
                    raise ValueError("PUBLIC_API_URL must use HTTPS in production")
                if "*" in self.allowed_origins_list:
                    raise ValueError("ALLOWED_ORIGINS cannot contain '*' in production")
            try:
                Fernet(self.encryption_key.encode() if self.encryption_key else b"")
            except Exception as exc:
                raise ValueError("ENCRYPTION_KEY must be a valid Fernet key") from exc

        if self.encryption_key_previous:
            try:
                Fernet(self.encryption_key_previous.encode())
            except Exception as exc:
                raise ValueError("ENCRYPTION_KEY_PREVIOUS must be a valid Fernet key") from exc

        for name in (
            "encryption_key_version",
            "encryption_key_previous_version",
        ):
            value = getattr(self, name)
            if not value or ":" in value:
                raise ValueError(f"{name.upper()} must be a short label without ':'")

        positive_job_settings = (
            "job_max_attempts",
            "job_timeout_seconds",
            "job_heartbeat_seconds",
            "job_stale_seconds",
            "job_retry_base_seconds",
            "job_retry_max_seconds",
            "job_shutdown_grace_seconds",
            "job_recovery_seconds",
            "job_event_retention_days",
            "worker_max_jobs",
        )
        for name in positive_job_settings:
            if getattr(self, name) <= 0:
                raise ValueError(f"{name.upper()} must be greater than zero")

        if self.use_object_storage and not self.s3_bucket:
            raise ValueError("S3_BUCKET is required when USE_OBJECT_STORAGE is enabled")
        if self.storage_signed_url_seconds <= 0:
            raise ValueError("STORAGE_SIGNED_URL_SECONDS must be greater than zero")
        if self.asset_retention_days <= 0:
            raise ValueError("ASSET_RETENTION_DAYS must be greater than zero")
        if self.max_asset_bytes <= 0:
            raise ValueError("MAX_ASSET_BYTES must be greater than zero")
        for name in ("sentry_traces_sample_rate", "otel_traces_sample_ratio"):
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise ValueError(f"{name.upper()} must be between 0 and 1")

        positive_graph_settings = (
            "react_max_steps",
            "react_timeout_seconds",
            "graph_node_retry_attempts",
            "graph_node_retry_initial_seconds",
            "graph_node_retry_max_seconds",
            "graph_node_timeout_seconds",
            "job_token_budget",
            "job_cost_budget_usd",
            "node_token_budget",
            "checkpoint_retention_days",
            "graph_writer_timeout_seconds",
            "editor_max_repairs",
            "editor_word_tolerance",
            "url_check_timeout_seconds",
            "originality_threshold",
            "publish_max_attempts",
            "publish_retry_base_seconds",
            "publish_retry_max_seconds",
        )
        for name in positive_graph_settings:
            if getattr(self, name) <= 0:
                raise ValueError(f"{name.upper()} must be greater than zero")
        if self.job_image_budget < 0:
            raise ValueError("JOB_IMAGE_BUDGET must be zero or greater")
        if not 0 <= self.editor_word_tolerance <= 1:
            raise ValueError("EDITOR_WORD_TOLERANCE must be between 0 and 1")
        if not 0 <= self.citation_coverage_target <= 1:
            raise ValueError("CITATION_COVERAGE_TARGET must be between 0 and 1")
        if not 0 <= self.quality_duplication_threshold <= 1:
            raise ValueError("QUALITY_DUPLICATION_THRESHOLD must be between 0 and 1")
        return self

    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cookies_secure(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.environment in {"staging", "production"}

    def share_url(self, job_id: str) -> str:
        return f"{self.public_app_url.rstrip('/')}/share/{job_id}"

    def api_url(self, path: str) -> str:
        return f"{self.public_api_url.rstrip('/')}/{path.lstrip('/')}"

    def cdn_url(self, key: str) -> str:
        if not self.cdn_base_url:
            return self.api_url(f"static/{key.lstrip('/')}")
        return f"{self.cdn_base_url.rstrip('/')}/{key.lstrip('/')}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings() -> None:
    """Clear the settings cache. Intended for tests."""
    get_settings.cache_clear()
