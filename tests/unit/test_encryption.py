from types import SimpleNamespace

import pytest

from app.services import encryption_service


def test_encrypt_decrypt_roundtrip() -> None:
    ciphertext, version = encryption_service.encrypt_secret("a-real-secret")

    assert ciphertext.startswith(f"{version}:")
    assert "a-real-secret" not in ciphertext
    assert encryption_service.decrypt_secret(ciphertext, version) == "a-real-secret"


def test_unknown_key_version_fails_closed() -> None:
    ciphertext, _ = encryption_service.encrypt_secret("a-real-secret")
    token = ciphertext.split(":", 1)[1]

    with pytest.raises(encryption_service.CredentialDecryptionError):
        encryption_service.decrypt_secret(f"v999:{token}", "v999")


def test_plaintext_is_not_accepted() -> None:
    with pytest.raises(encryption_service.CredentialDecryptionError):
        encryption_service.decrypt_secret("not-a-fernet-token", "v1")


def test_missing_key_fails_closed(monkeypatch) -> None:
    monkeypatch.setattr(
        encryption_service,
        "get_settings",
        lambda: SimpleNamespace(
            encryption_key=None,
            encryption_key_version="v1",
            encryption_key_previous=None,
            encryption_key_previous_version="v0",
        ),
    )

    with pytest.raises(encryption_service.CredentialEncryptionError):
        encryption_service.encrypt_secret("secret")
    with pytest.raises(encryption_service.CredentialDecryptionError):
        encryption_service.decrypt_secret("v1:token", "v1")
