from sqlmodel import select

from app.container import get_container
from app.database import get_session
from app.schemas.db_models import IntegrationCredential
from app.services import linkedin_oauth
from app.settings import get_settings
from tests.helpers import create_user


def test_oauth_state_roundtrip_and_tamper_rejection() -> None:
    state = linkedin_oauth.build_state(42)
    assert linkedin_oauth.verify_state(state) == 42
    assert linkedin_oauth.verify_state(state + "x") is None


def test_authorize_url_requires_configuration(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "linkedin_client_id", "client")
    monkeypatch.setattr(settings, "linkedin_redirect_uri", "https://app/cb")
    url = linkedin_oauth.authorize_url("state")
    assert "client_id=client" in url
    assert "state=state" in url
    assert "w_member_social" in url


def test_oauth_callback_stores_the_credential(client, monkeypatch) -> None:
    user = create_user()

    async def fake_exchange(code: str):
        return {
            "access_token": "access",
            "refresh_token": "refresh",
            "expires_in": 3600,
        }

    async def fake_urn(token: str):
        return "urn:li:person:123"

    monkeypatch.setattr(linkedin_oauth, "exchange_code", fake_exchange)
    monkeypatch.setattr(
        get_container().linkedin,
        "get_user_urn",
        fake_urn,
    )
    state = linkedin_oauth.build_state(user.id or 0)

    response = client.get(
        f"/api/v1/auth/linkedin/oauth/callback?code=code&state={state}",
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert "/studio/publishing/linkedin?linkedin=connected" in response.headers["location"]
    with next(get_session()) as session:
        credential = session.exec(
            select(IntegrationCredential).where(
                IntegrationCredential.user_id == user.id,
                IntegrationCredential.provider == "linkedin",
            )
        ).one()
    assert credential.encrypted_secret
    assert credential.refresh_token_encrypted
