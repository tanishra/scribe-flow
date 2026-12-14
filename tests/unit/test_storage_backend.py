import hashlib
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from sqlmodel import select

from app.adapters.storage_local import LocalStorageAdapter
from app.adapters.storage_s3 import S3StorageAdapter
from app.database import get_session
from app.ports.storage import StorageError, StoredObject
from app.schemas.db_models import Asset
from app.services import asset_service, storage_service
from tests.helpers import create_user


def _local_adapter(tmp_path) -> LocalStorageAdapter:
    return LocalStorageAdapter(
        outputs_root=tmp_path,
        blog_root=tmp_path / "blogs",
        image_root=tmp_path / "images",
        profile_root=tmp_path / "profiles",
    )


def test_local_adapter_roundtrip_and_checksum(tmp_path) -> None:
    adapter = _local_adapter(tmp_path)
    stored = adapter.put("images/1/job/a.png", b"png-bytes", "image/png")

    assert adapter.exists("images/1/job/a.png")
    assert adapter.get("images/1/job/a.png") == b"png-bytes"
    assert stored.size == 9
    assert len(stored.checksum) == 64
    adapter.delete("images/1/job/a.png")
    assert adapter.get("images/1/job/a.png") is None


@pytest.mark.parametrize("key", ["../escape", "/etc/passwd", "blogs/../x", ""])
def test_local_adapter_rejects_unsafe_keys(tmp_path, key) -> None:
    adapter = _local_adapter(tmp_path)
    with pytest.raises(StorageError):
        adapter.put(key, b"x", "text/plain")


def test_storage_service_records_asset_and_signs_url(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    user = create_user()

    storage_service.write_blog(user.id or 0, "job-assets", "# Body")
    storage_service.write_image_bytes(
        user.id or 0,
        "job-assets",
        "one.png",
        b"png-bytes",
    )

    with next(get_session()) as session:
        assets = session.exec(
            select(Asset).where(Asset.job_id == "job-assets")
        ).all()
    assert {asset.kind for asset in assets} == {"blog", "image"}
    assert all(len(asset.checksum) == 64 for asset in assets)

    signed = storage_service.signed_asset_url(
        user.id or 0,
        "job-assets",
        "one.png",
        expires_seconds=60,
    )
    query = parse_qs(urlparse(signed).query)
    assert storage_service.verify_asset_signature(
        "job-assets",
        "one.png",
        query["expires"][0],
        query["signature"][0],
    )
    assert not storage_service.verify_asset_signature(
        "job-assets",
        "one.png",
        "1",
        query["signature"][0],
    )


def test_orphaned_asset_detection(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    user = create_user()

    storage_service.write_image_bytes(
        user.id or 0,
        "orphan-job",
        "one.png",
        b"png-bytes",
    )

    with next(get_session()) as session:
        orphans = asset_service.orphaned_assets(session)
    assert any(asset.job_id == "orphan-job" for asset in orphans)


class _Body:
    def __init__(self, data: bytes):
        self.data = data

    def read(self) -> bytes:
        return self.data


class _FakeS3:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}

    def put_object(self, *, Bucket, Key, Body, ContentType, Metadata):
        self.objects[Key] = Body
        self.content_types[Key] = ContentType

    def get_object(self, *, Bucket, Key):
        if Key not in self.objects:
            raise _NotFound()
        return {"Body": _Body(self.objects[Key])}

    def head_object(self, *, Bucket, Key):
        if Key not in self.objects:
            raise _NotFound()
        return {}

    def delete_object(self, *, Bucket, Key):
        self.objects.pop(Key, None)

    def generate_presigned_url(self, operation, *, Params, ExpiresIn):
        return f"https://signed.example/{Params['Key']}?expires={ExpiresIn}"

    def get_paginator(self, name):
        objects = self.objects

        class Paginator:
            def paginate(self, *, Bucket, Prefix):
                yield {
                    "Contents": [
                        {"Key": key}
                        for key in sorted(objects)
                        if key.startswith(Prefix)
                    ]
                }

        return Paginator()


class _NotFound(Exception):
    response = {
        "Error": {"Code": "NoSuchKey"},
        "ResponseMetadata": {"HTTPStatusCode": 404},
    }


def _s3_settings():
    return SimpleNamespace(
        s3_bucket="bucket",
        s3_endpoint_url=None,
        s3_region="auto",
        s3_access_key_id=None,
        s3_secret_access_key=None,
        s3_force_path_style=False,
        cdn_base_url="https://cdn.example",
    )


def test_s3_adapter_roundtrip_sign_and_multi_instance(monkeypatch) -> None:
    fake = _FakeS3()
    monkeypatch.setattr("boto3.client", lambda *args, **kwargs: fake)
    first = S3StorageAdapter(_s3_settings())
    second = S3StorageAdapter(_s3_settings())

    stored = first.put("images/1/job/a.png", b"png-bytes", "image/png")
    assert second.get("images/1/job/a.png") == b"png-bytes"
    assert second.exists("images/1/job/a.png")
    assert stored.checksum
    assert first.signed_url("images/1/job/a.png", 60).startswith(
        "https://signed.example/"
    )
    assert first.public_url("images/1/job/a.png") == (
        "https://cdn.example/images/1/job/a.png"
    )
    second.delete("images/1/job/a.png")
    assert first.get("images/1/job/a.png") is None


def test_s3_adapter_rejects_unsafe_key(monkeypatch) -> None:
    fake = _FakeS3()
    monkeypatch.setattr("boto3.client", lambda *args, **kwargs: fake)
    adapter = S3StorageAdapter(_s3_settings())

    with pytest.raises(StorageError):
        adapter.put("../escape", b"x", "text/plain")


class _MemoryAdapter:
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def put(self, key, data, content_type):
        self.objects[key] = data
        return StoredObject(
            key=key,
            size=len(data),
            checksum=hashlib.sha256(data).hexdigest(),
            content_type=content_type,
        )

    def get(self, key):
        return self.objects.get(key)

    def delete(self, key):
        self.objects.pop(key, None)

    def exists(self, key):
        return key in self.objects

    def signed_url(self, key, expires_seconds):
        return None

    def public_url(self, key):
        return None

    def list_keys(self, prefix=""):
        return sorted(key for key in self.objects if key.startswith(prefix))


def test_dual_read_falls_back_to_local_files(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    monkeypatch.setattr(storage_service.settings, "storage_dual_read", True)
    storage_service.set_adapter(_MemoryAdapter())

    blog_path = storage_service.blog_path(1, "job-dual")
    blog_path.parent.mkdir(parents=True)
    blog_path.write_text("# Legacy", encoding="utf-8")
    image_path = storage_service.image_path(1, "job-dual", "legacy.png")
    image_path.parent.mkdir(parents=True)
    image_path.write_bytes(b"legacy-image")

    assert storage_service.read_blog(1, "job-dual") == "# Legacy"
    assert storage_service.read_image_bytes(1, "job-dual", "legacy.png") == (
        b"legacy-image"
    )
    assert storage_service.image_exists(1, "job-dual", "legacy.png")


def test_two_jobs_cannot_share_an_object_key(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    user = create_user()

    first = storage_service.write_image_bytes(
        user.id or 0,
        "job-one",
        "same.png",
        b"one",
    )
    second = storage_service.write_image_bytes(
        user.id or 0,
        "job-two",
        "same.png",
        b"two",
    )

    assert first != second
    with next(get_session()) as session:
        keys = session.exec(
            select(Asset.object_key).where(
                Asset.object_key.in_([first, second])
            )
        ).all()
    assert set(keys) == {first, second}


def test_migration_script_copies_files_and_records_assets(
    monkeypatch,
    tmp_path,
    capsys,
) -> None:
    import sys

    import scripts.migrate_storage as migrate_storage

    blog_root = tmp_path / "blogs"
    image_root = tmp_path / "images"
    monkeypatch.setattr(storage_service, "BLOG_ROOT", blog_root)
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", image_root)
    adapter = _MemoryAdapter()
    storage_service.set_adapter(adapter)

    (blog_root / "1" / "job-migrate").mkdir(parents=True)
    (blog_root / "1" / "job-migrate" / "blog.md").write_text(
        "# Migrated",
        encoding="utf-8",
    )
    (image_root / "1" / "job-migrate").mkdir(parents=True)
    (image_root / "1" / "job-migrate" / "one.png").write_bytes(b"png")

    monkeypatch.setattr(sys, "argv", ["migrate_storage.py", "--apply"])
    migrate_storage.main()

    assert adapter.objects["blogs/1/job-migrate/blog.md"] == b"# Migrated"
    assert adapter.objects["images/1/job-migrate/one.png"] == b"png"
    with next(get_session()) as session:
        assets = session.exec(
            select(Asset).where(Asset.job_id == "job-migrate")
        ).all()
    assert {asset.kind for asset in assets} == {"blog", "image"}
    assert "Applied: 1 blog(s), 1 image(s)" in capsys.readouterr().out

