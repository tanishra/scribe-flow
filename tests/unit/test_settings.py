import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.settings import Settings


def _production_kwargs(**overrides):
    values = {
        "_env_file": None,
        "environment": "production",
        "secret_key": "x" * 40,
        "database_url": "postgresql://user:pass@localhost:5432/db",
        "encryption_key": Fernet.generate_key().decode(),
        "google_client_id": "client",
        "openai_api_key": "key",
        "public_app_url": "https://app.example.com",
        "public_api_url": "https://api.example.com",
    }
    values.update(overrides)
    return values


def test_defaults_are_development_safe() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        allowed_origins="http://localhost:5173,http://localhost:3000",
        public_app_url="http://localhost:5173",
        public_api_url="http://localhost:8000",
    )
    assert settings.environment == "test"
    assert settings.allowed_origins_list == ["http://localhost:5173", "http://localhost:3000"]
    assert settings.share_url("abc") == "http://localhost:5173/share/abc"
    assert settings.api_url("/static/x.png") == "http://localhost:8000/static/x.png"


def test_postgres_scheme_is_normalised() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url="postgres://user:pass@localhost:5432/db",
    )
    assert settings.database_url == "postgresql://user:pass@localhost:5432/db"


def test_production_requires_real_settings() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            secret_key="",
            database_url="sqlite:///database.db",
        )


def test_production_rejects_placeholder_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(**_production_kwargs(secret_key="SUPER_SECRET_KEY_PLEASE_CHANGE"))


def test_production_rejects_sqlite() -> None:
    with pytest.raises(ValidationError):
        Settings(**_production_kwargs(database_url="sqlite:///database.db"))


def test_production_rejects_insecure_public_urls() -> None:
    with pytest.raises(ValidationError):
        Settings(**_production_kwargs(public_app_url="http://app.example.com"))


def test_production_rejects_wildcard_origins() -> None:
    with pytest.raises(ValidationError):
        Settings(**_production_kwargs(allowed_origins="*"))


def test_object_storage_requires_a_bucket() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="test",
            use_object_storage=True,
        )


def test_job_settings_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="test", job_max_attempts=0)


def test_cookie_security_defaults_by_environment() -> None:
    test_settings = Settings(_env_file=None, environment="test")
    production_settings = Settings(**_production_kwargs())

    assert test_settings.cookies_secure is False
    assert production_settings.cookies_secure is True
    assert Settings(
        _env_file=None,
        environment="test",
        cookie_domain="",
    ).cookie_domain is None
