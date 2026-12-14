"""Local filesystem storage adapter used for development and tests."""

from __future__ import annotations

import hashlib
from pathlib import Path

from ..ports.storage import StorageError, StoredObject


class LocalStorageAdapter:
    def __init__(
        self,
        *,
        outputs_root: Path,
        blog_root: Path,
        image_root: Path,
        profile_root: Path,
    ) -> None:
        self.outputs_root = outputs_root
        self.blog_root = blog_root
        self.image_root = image_root
        self.profile_root = profile_root

    def _path(self, key: str) -> Path:
        if not key or key.startswith("/") or "\\" in key:
            raise StorageError("Invalid storage key.")
        parts = Path(key).parts
        if any(part in {"", ".", ".."} for part in parts):
            raise StorageError("Invalid storage key.")

        if parts[0] == "blogs":
            root = self.blog_root
            candidate = root.joinpath(*parts[1:])
        elif parts[0] == "images":
            root = self.image_root
            candidate = root.joinpath(*parts[1:])
        elif parts[0] == "profiles":
            root = self.profile_root
            candidate = root.joinpath(*parts[1:])
        else:
            root = self.outputs_root
            candidate = root.joinpath(*parts)

        resolved_root = root.resolve()
        resolved = candidate.resolve()
        if not resolved.is_relative_to(resolved_root):
            raise StorageError("Storage key escapes its root.")
        return resolved

    def put(self, key: str, data: bytes, content_type: str) -> StoredObject:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return StoredObject(
            key=key,
            size=len(data),
            checksum=hashlib.sha256(data).hexdigest(),
            content_type=content_type,
        )

    def get(self, key: str) -> bytes | None:
        path = self._path(key)
        return path.read_bytes() if path.exists() else None

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()

    def exists(self, key: str) -> bool:
        return self._path(key).exists()

    def signed_url(self, key: str, expires_seconds: int) -> str | None:
        return None

    def public_url(self, key: str) -> str | None:
        return None

    def list_keys(self, prefix: str = "") -> list[str]:
        keys: list[str] = []
        for root_name, root in (
            ("blogs", self.blog_root),
            ("images", self.image_root),
            ("profiles", self.profile_root),
        ):
            if not root.exists():
                continue
            for path in root.rglob("*"):
                if path.is_file():
                    relative = path.relative_to(root).as_posix()
                    key = f"{root_name}/{relative}"
                    if key.startswith(prefix):
                        keys.append(key)
        return sorted(keys)
