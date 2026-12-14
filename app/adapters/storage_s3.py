"""S3-compatible storage adapter (AWS S3, Cloudflare R2, Supabase Storage)."""

from __future__ import annotations

import hashlib
from typing import Any

from ..ports.storage import StorageError, StoredObject
from ..settings import get_settings


class S3StorageAdapter:
    def __init__(self, settings=None) -> None:
        self.settings = settings or get_settings()
        if not self.settings.s3_bucket:
            raise StorageError("S3_BUCKET is required for object storage.")
        self._client_instance: Any = None

    def _client(self) -> Any:
        if self._client_instance is not None:
            return self._client_instance

        import boto3
        from botocore.config import Config

        addressing_style = (
            "path" if self.settings.s3_force_path_style else "virtual"
        )
        config = Config(
            signature_version="s3v4",
            s3={"addressing_style": addressing_style},
            retries={"max_attempts": 3, "mode": "standard"},
        )
        self._client_instance = boto3.client(
            "s3",
            endpoint_url=self.settings.s3_endpoint_url or None,
            region_name=self.settings.s3_region,
            aws_access_key_id=self.settings.s3_access_key_id or None,
            aws_secret_access_key=self.settings.s3_secret_access_key or None,
            config=config,
        )
        return self._client_instance

    def _validate_key(self, key: str) -> None:
        if (
            not key
            or key.startswith("/")
            or "\\" in key
            or any(part in {"", ".", ".."} for part in key.split("/"))
        ):
            raise StorageError("Invalid object key.")

    def put(self, key: str, data: bytes, content_type: str) -> StoredObject:
        self._validate_key(key)
        checksum = hashlib.sha256(data).hexdigest()
        self._client().put_object(
            Bucket=self.settings.s3_bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            Metadata={"sha256": checksum},
        )
        return StoredObject(
            key=key,
            size=len(data),
            checksum=checksum,
            content_type=content_type,
        )

    def get(self, key: str) -> bytes | None:
        self._validate_key(key)
        try:
            response = self._client().get_object(
                Bucket=self.settings.s3_bucket,
                Key=key,
            )
        except Exception as exc:
            if _is_not_found(exc):
                return None
            raise StorageError("Could not read the object.") from exc
        return response["Body"].read()

    def delete(self, key: str) -> None:
        self._validate_key(key)
        try:
            self._client().delete_object(
                Bucket=self.settings.s3_bucket,
                Key=key,
            )
        except Exception as exc:
            if _is_not_found(exc):
                return
            raise StorageError("Could not delete the object.") from exc

    def exists(self, key: str) -> bool:
        self._validate_key(key)
        try:
            self._client().head_object(
                Bucket=self.settings.s3_bucket,
                Key=key,
            )
            return True
        except Exception as exc:
            if _is_not_found(exc):
                return False
            raise StorageError("Could not check the object.") from exc

    def signed_url(self, key: str, expires_seconds: int) -> str | None:
        self._validate_key(key)
        try:
            return self._client().generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self.settings.s3_bucket,
                    "Key": key,
                },
                ExpiresIn=expires_seconds,
            )
        except Exception as exc:
            raise StorageError("Could not sign the object URL.") from exc

    def public_url(self, key: str) -> str | None:
        self._validate_key(key)
        if not self.settings.cdn_base_url:
            return None
        return f"{self.settings.cdn_base_url.rstrip('/')}/{key.lstrip('/')}"

    def list_keys(self, prefix: str = "") -> list[str]:
        keys: list[str] = []
        paginator = self._client().get_paginator("list_objects_v2")
        for page in paginator.paginate(
            Bucket=self.settings.s3_bucket,
            Prefix=prefix,
        ):
            keys.extend(item["Key"] for item in page.get("Contents", []))
        return sorted(keys)


def _is_not_found(exc: Exception) -> bool:
    response = getattr(exc, "response", None) or {}
    code = str(response.get("Error", {}).get("Code", ""))
    status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    return code in {"404", "NoSuchKey", "NotFound"} or status == 404
