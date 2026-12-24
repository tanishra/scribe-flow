import pytest
from sqlmodel import select

from app.database import get_session
from app.schemas.db_models import AuditLog, Blog, IntegrationCredential, User
from app.services import credential_service, encryption_service
from tests.helpers import auth_headers, create_user


def _rows(user_id: int) -> list[IntegrationCredential]:
    with next(get_session()) as session:
        return list(
            session.exec(
                select(IntegrationCredential).where(
                    IntegrationCredential.user_id == user_id
                )
            ).all()
        )


def test_profile_update_encrypts_credentials(client) -> None:
    user = create_user()

    response = client.patch(
        "/api/v1/auth/profile",
        headers=auth_headers(user),
        json={
            "devto_api_key": "devto-plaintext-secret",
            "hashnode_api_key": "hashnode-plaintext-secret",
            "hashnode_publication_id": "publication-1",
            "linkedin_access_token": "linkedin-plaintext-secret",
            "linkedin_urn": "urn:li:person:test",
        },
    )

    assert response.status_code == 200
    assert not hasattr(User, "devto_api_key")
    rows = {row.provider: row for row in _rows(user.id)}
    assert set(rows) == {"devto", "hashnode", "linkedin"}
    for row in rows.values():
        assert row.encrypted_secret.startswith(f"{row.key_version}:")
        assert "plaintext-secret" not in row.encrypted_secret

    body = response.json()
    assert body["integrations"]["devto"]["connected"] is True
    assert "devto-plaintext-secret" not in str(body)


def test_credential_is_unreadable_with_unknown_key_version(client) -> None:
    user = create_user()
    with next(get_session()) as session:
        credential = credential_service.set_credential(
            session,
            user_id=user.id or 0,
            provider="devto",
            secret="secret-value",
        )
        token = credential.encrypted_secret.split(":", 1)[1]
        credential.encrypted_secret = f"v999:{token}"
        credential.key_version = "v999"
        session.add(credential)
        session.commit()

    with next(get_session()) as session:
        with pytest.raises(credential_service.CredentialError) as exc:
            credential_service.resolve(
                session,
                user_id=user.id or 0,
                provider="devto",
            )
    assert "secret-value" not in str(exc.value)


def test_plaintext_credentials_fail_closed(client) -> None:
    user = create_user()
    with next(get_session()) as session:
        credential = credential_service.set_credential(
            session,
            user_id=user.id or 0,
            provider="medium",
            secret="temporary",
        )
        credential.encrypted_secret = "plaintext-token"
        session.add(credential)
        session.commit()

    with next(get_session()) as session:
        with pytest.raises(encryption_service.CredentialDecryptionError):
            encryption_service.decrypt_secret("plaintext-token", "v1")
        with pytest.raises(credential_service.CredentialError):
            credential_service.resolve(
                session,
                user_id=user.id or 0,
                provider="medium",
            )


def test_credential_access_is_audited(client) -> None:
    user = create_user()
    with next(get_session()) as session:
        credential_service.set_credential(
            session,
            user_id=user.id or 0,
            provider="devto",
            secret="audited-secret",
        )
        credential_service.resolve(
            session,
            user_id=user.id or 0,
            provider="devto",
            actor_id=user.id,
        )

    with next(get_session()) as session:
        entry = session.exec(
            select(AuditLog)
            .where(
                AuditLog.action == "credential.accessed",
                AuditLog.actor_id == user.id,
                AuditLog.target_id == "devto",
            )
            .order_by(AuditLog.id.desc())
        ).first()
    assert entry is not None
    assert entry.actor_id == user.id
    assert entry.target_id == "devto"
    assert "audited-secret" not in entry.metadata_json


def test_empty_profile_credential_deletes_it(client) -> None:
    user = create_user()
    with next(get_session()) as session:
        credential_service.set_credential(
            session,
            user_id=user.id or 0,
            provider="devto",
            secret="remove-me",
        )

    response = client.patch(
        "/api/v1/auth/profile",
        headers=auth_headers(user),
        json={"devto_api_key": ""},
    )

    assert response.status_code == 200
    assert response.json()["integrations"]["devto"]["connected"] is False
    assert _rows(user.id) == []


def test_publish_refuses_a_missing_credential(client) -> None:
    user = create_user()
    with next(get_session()) as session:
        session.add(
            Blog(
                job_id="job-without-credentials",
                user_id=user.id,
                topic="Test",
                title="Test",
                status="completed",
            )
        )
        session.commit()

    response = client.post(
        "/api/v1/publish/devto/job-without-credentials",
        headers=auth_headers(user),
    )

    assert response.status_code == 400
    assert "not connected" in response.json()["detail"]


def test_integration_endpoint_connects_and_disconnects(client) -> None:
    user = create_user()

    response = client.patch(
        "/api/v1/auth/integrations/devto",
        headers=auth_headers(user),
        json={"secret": "integration-endpoint-secret"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["integrations"]["devto"]["connected"] is True
    assert "integration-endpoint-secret" not in str(body)

    response = client.delete(
        "/api/v1/auth/integrations/devto",
        headers=auth_headers(user),
    )
    assert response.status_code == 200
    assert response.json()["integrations"]["devto"]["connected"] is False


def test_integration_endpoint_validates_payload(client) -> None:
    user = create_user()

    response = client.patch(
        "/api/v1/auth/integrations/hashnode",
        headers=auth_headers(user),
        json={"secret": "token-without-publication"},
    )
    assert response.status_code == 400

    response = client.patch(
        "/api/v1/auth/integrations/medium",
        headers=auth_headers(user),
        json={"secret": "not-supported"},
    )
    assert response.status_code == 400

    response = client.patch(
        "/api/v1/auth/integrations/unknown",
        headers=auth_headers(user),
        json={"secret": "x"},
    )
    assert response.status_code == 404
