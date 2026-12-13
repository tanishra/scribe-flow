"""Versioned encryption for provider credentials.

The environment supplies a small key ring. Every ciphertext is prefixed with
its key version (``v1:<fernet-token>``) and the version is also stored in the
credential row, so a key can be rotated without guessing which key encrypted
which value. Decryption fails closed: there is no plaintext fallback.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from ..settings import get_settings


class CredentialEncryptionError(Exception):
    """Raised when a credential cannot be encrypted."""


class CredentialDecryptionError(Exception):
    """Raised when a credential cannot be decrypted or its key is unknown."""


def _key_ring() -> dict[str, str]:
    settings = get_settings()
    ring: dict[str, str] = {}
    if settings.encryption_key:
        ring[settings.encryption_key_version] = settings.encryption_key
    if settings.encryption_key_previous:
        ring[settings.encryption_key_previous_version] = settings.encryption_key_previous
    return ring


def encrypt_secret(value: str) -> tuple[str, str]:
    """Return ``(prefixed_ciphertext, key_version)`` for a secret."""
    settings = get_settings()
    if not settings.encryption_key:
        raise CredentialEncryptionError("ENCRYPTION_KEY is not configured.")

    try:
        token = Fernet(settings.encryption_key.encode()).encrypt(value.encode()).decode()
    except Exception as exc:
        raise CredentialEncryptionError("Credential could not be encrypted.") from exc

    version = settings.encryption_key_version
    return f"{version}:{token}", version


def _split(ciphertext: str, key_version: str | None) -> tuple[str, str]:
    prefix, separator, token = ciphertext.partition(":")
    if separator and prefix.startswith("v"):
        return prefix, token
    # Legacy rows may have an unprefixed Fernet token. The version column is
    # authoritative for those during the migration window.
    return key_version or get_settings().encryption_key_version, ciphertext


def decrypt_secret(ciphertext: str, key_version: str | None = None) -> str:
    """Decrypt a versioned ciphertext or fail closed."""
    if not ciphertext:
        raise CredentialDecryptionError("Credential is empty.")

    version, token = _split(ciphertext, key_version)
    key = _key_ring().get(version)
    if not key:
        raise CredentialDecryptionError("Credential uses an unknown key version.")

    try:
        return Fernet(key.encode()).decrypt(token.encode()).decode()
    except (InvalidToken, ValueError, TypeError) as exc:
        raise CredentialDecryptionError("Credential could not be decrypted.") from exc


def decrypt_legacy(ciphertext: str) -> str:
    """Decrypt a pre-vault Fernet token with the current key.

    Used only by the one-time data migration. It never treats the input as
    plaintext; an invalid token aborts the migration.
    """
    settings = get_settings()
    if not settings.encryption_key:
        raise CredentialDecryptionError("ENCRYPTION_KEY is not configured.")

    try:
        return Fernet(settings.encryption_key.encode()).decrypt(ciphertext.encode()).decode()
    except (InvalidToken, ValueError, TypeError) as exc:
        raise CredentialDecryptionError("Legacy credential could not be decrypted.") from exc


def mask_secret(value: str | None) -> str | None:
    """Return a safe hint such as ``••••abcd`` and never the full secret."""
    if not value:
        return None
    if len(value) <= 4:
        return "••••"
    return f"••••{value[-4:]}"
