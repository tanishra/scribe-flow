import pytest

from app.services import auth_service


def _token_info(**overrides):
    values = {
        "iss": "accounts.google.com",
        "email": "user@example.com",
        "sub": "google-subject-123",
        "email_verified": True,
    }
    values.update(overrides)
    return values


@pytest.mark.asyncio
async def test_verify_google_token_passes_audience(monkeypatch) -> None:
    captured = {}

    def fake_verify(token, request, audience=None):
        captured["token"] = token
        captured["audience"] = audience
        return _token_info()

    monkeypatch.setattr(auth_service.id_token, "verify_oauth2_token", fake_verify)

    result = await auth_service.verify_google_token("valid-token")

    assert result is not None
    assert result["email"] == "user@example.com"
    assert captured["audience"] == "test-google-client-id"
    assert captured["token"] == "valid-token"


@pytest.mark.asyncio
async def test_verify_google_token_rejects_wrong_audience(monkeypatch) -> None:
    def fake_verify(token, request, audience=None):
        if audience != "test-google-client-id":
            raise ValueError("wrong audience")
        return _token_info()

    monkeypatch.setattr(auth_service.id_token, "verify_oauth2_token", fake_verify)

    assert await auth_service.verify_google_token("token") is not None


@pytest.mark.asyncio
async def test_verify_google_token_rejects_unverified_email(monkeypatch) -> None:
    monkeypatch.setattr(
        auth_service.id_token,
        "verify_oauth2_token",
        lambda token, request, audience=None: _token_info(email_verified=False),
    )

    assert await auth_service.verify_google_token("token") is None


@pytest.mark.asyncio
async def test_verify_google_token_rejects_wrong_issuer(monkeypatch) -> None:
    monkeypatch.setattr(
        auth_service.id_token,
        "verify_oauth2_token",
        lambda token, request, audience=None: _token_info(iss="https://evil.example.com"),
    )

    assert await auth_service.verify_google_token("token") is None


@pytest.mark.asyncio
async def test_verify_google_token_rejects_invalid_token(monkeypatch) -> None:
    def raise_value_error(token, request, audience=None):
        raise ValueError("bad token")

    monkeypatch.setattr(auth_service.id_token, "verify_oauth2_token", raise_value_error)

    assert await auth_service.verify_google_token("token") is None


@pytest.mark.asyncio
async def test_verify_google_token_requires_client_id(monkeypatch) -> None:
    monkeypatch.setattr(auth_service.settings, "google_client_id", None)

    assert await auth_service.verify_google_token("token") is None
