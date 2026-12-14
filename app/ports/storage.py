"""Storage port for local and S3-compatible adapters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class StorageError(RuntimeError):
    pass


@dataclass(frozen=True)
class StoredObject:
    key: str
    size: int
    checksum: str
    content_type: str


class StoragePort(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> StoredObject: ...

    def get(self, key: str) -> bytes | None: ...

    def delete(self, key: str) -> None: ...

    def exists(self, key: str) -> bool: ...

    def signed_url(self, key: str, expires_seconds: int) -> str | None: ...

    def public_url(self, key: str) -> str | None: ...

    def list_keys(self, prefix: str = "") -> list[str]: ...
