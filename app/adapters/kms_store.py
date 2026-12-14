"""Fernet-backed secret store.

The interface is intentionally KMS-shaped so a cloud KMS adapter can replace
the local key ring without touching the credential service.
"""

from __future__ import annotations

from ..services import encryption_service


class KMSStore:
    def encrypt(self, value: str) -> tuple[str, str]:
        return encryption_service.encrypt_secret(value)

    def decrypt(self, ciphertext: str, key_version: str | None = None) -> str:
        return encryption_service.decrypt_secret(ciphertext, key_version)

    def mask(self, value: str | None) -> str | None:
        return encryption_service.mask_secret(value)
