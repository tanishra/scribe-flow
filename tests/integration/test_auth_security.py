from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.database import get_session
from app.routers import auth as auth_router
from app.schemas.db_models import User
from app.services import credential_service
from app.services.auth_service import create_access_token
from app.services.credit_service import credit_service

SECRET_FIELDS = {
    "devto_api_key",
    "hashnode_api_key",
    "hashnode_publication_id",
    "medium_token",
    "linkedin_access_token",
    "linkedin_urn",
    "password_hash",
}


def _create_user(**overrides) -> User:
    with next(get_session()) as session:
        user = User(
            email=overrides.pop("email", f"{uuid4().hex}@example.com"),
            credits_left=3,
            onboarding_completed=True,
            **overrides,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        credit_service.ensure_account(session, user.id or 0, commit=True)
        return user


def _headers(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


def _credential(
    user: User,
    provider: str,
    secret: str,
    config: dict[str, str] | None = None,
) -> None:
    with next(get_session()) as session:
        credential_service.set_credential(
            session,
            user_id=user.id or 0,
            provider=provider,
            secret=secret,
            config=config,
            actor_id=user.id,
        )


def test_mock_login_is_rejected(client, monkeypatch) -> None:
    async def reject(_token: str):
        return None

    monkeypatch.setattr(auth_router, "verify_google_token", reject)

    response = client.post(
        "/api/v1/auth/google-login",
        json={"token": "mock:admin@example.com"},
    )

    assert response.status_code == 401


def test_google_login_creates_user_and_returns_safe_profile(client, monkeypatch) -> None:
    async def accept(_token: str):
        return {
            "iss": "accounts.google.com",
            "email": f"{uuid4().hex}@example.com",
            "email_verified": True,
            "name": "Safe User",
            "sub": "google-subject-safe",
        }

    monkeypatch.setattr(auth_router, "verify_google_token", accept)

    response = client.post("/api/v1/auth/google-login", json={"token": "valid"})
    assert response.status_code == 200
    token = response.json()["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    body = me.json()
    assert SECRET_FIELDS.isdisjoint(body)
    assert set(body["integrations"]) == {"devto", "hashnode", "medium", "linkedin"}
    assert body["integrations"]["devto"]["connected"] is False


def test_google_login_rejects_mismatched_google_identity(client, monkeypatch) -> None:
    email = f"{uuid4().hex}@example.com"
    _create_user(email=email, google_id="old-google-id")

    async def accept(_token: str):
        return {
            "iss": "accounts.google.com",
            "email": email,
            "email_verified": True,
            "sub": "new-google-id",
        }

    monkeypatch.setattr(auth_router, "verify_google_token", accept)

    response = client.post("/api/v1/auth/google-login", json={"token": "valid"})

    assert response.status_code == 409


def test_me_hides_integration_secrets_and_masks_hints(client) -> None:
    user = _create_user()
    _credential(user, "devto", "super-secret-devto-key")
    _credential(
        user,
        "hashnode",
        "hashnode-secret",
        {"publication_id": "publication-123"},
    )
    _credential(user, "medium", "medium-secret")
    _credential(
        user,
        "linkedin",
        "linkedin-secret",
        {"urn": "urn:li:person:abc"},
    )

    response = client.get("/api/v1/auth/me", headers=_headers(user))

    assert response.status_code == 200
    body = response.json()
    assert SECRET_FIELDS.isdisjoint(body)
    assert body["integrations"]["devto"] == {
        "provider": "devto",
        "connected": True,
        "masked_hint": "••••-key",
        "last_updated": body["integrations"]["devto"]["last_updated"],
    }
    assert body["integrations"]["devto"]["masked_hint"] != "super-secret-devto-key"
    assert body["integrations"]["hashnode"]["connected"] is True
    assert body["integrations"]["medium"]["connected"] is True
    assert body["integrations"]["linkedin"]["connected"] is True


def test_integrations_endpoint_is_safe(client) -> None:
    user = _create_user()
    _credential(user, "devto", "another-secret-key")

    response = client.get("/api/v1/auth/integrations", headers=_headers(user))

    assert response.status_code == 200
    body = response.json()
    assert body["devto"]["connected"] is True
    assert body["devto"]["masked_hint"] == "••••-key"
    assert "another-secret-key" not in str(body)


def test_profile_update_is_write_only(client) -> None:
    user = _create_user()

    response = client.patch(
        "/api/v1/auth/profile",
        headers=_headers(user),
        json={"devto_api_key": "new-devto-secret"},
    )

    assert response.status_code == 200
    body = response.json()
    assert SECRET_FIELDS.isdisjoint(body)
    assert body["integrations"]["devto"]["connected"] is True

    me = client.get("/api/v1/auth/me", headers=_headers(user))
    assert me.json()["integrations"]["devto"]["connected"] is True


def test_admin_users_hides_secrets(client) -> None:
    admin = _create_user(is_admin=True)
    _credential(admin, "devto", "admin-secret-key")

    response = client.get("/api/v1/admin/users", headers=_headers(admin))

    assert response.status_code == 200
    users = response.json()
    assert users
    for user in users:
        assert SECRET_FIELDS.isdisjoint(user)
        assert "integrations" in user
        assert "admin-secret-key" not in str(user)


def test_email_is_unique() -> None:
    email = f"{uuid4().hex}@example.com"
    _create_user(email=email)

    with pytest.raises(IntegrityError):
        with next(get_session()) as session:
            session.add(User(email=email, credits_left=3))
            session.commit()
