"""Secret-encryption port for the credential vault."""

from __future__ import annotations

from typing import Protocol


class SecretStore(Protocol):
    def encrypt(self, value: str) -> tuple[str, str]: ...

    def decrypt(self, ciphertext: str, key_version: str | None = None) -> str: ...

    def mask(self, value: str | None) -> str | None: ...
