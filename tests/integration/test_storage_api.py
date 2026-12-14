import hashlib
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

from sqlmodel import select

from app.database import get_session
from app.ports.storage import StoredObject
from app.schemas.db_models import Asset, Blog
from app.services import storage_service
from tests.helpers import auth_headers, create_user


class MemoryStorage:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}
        self.signed: list[str] = []

    def put(self, key, data, content_type):
        self.objects[key] = data
        self.content_types[key] = content_type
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
        url = f"https://signed.example/{key}?expires={expires_seconds}"
        self.signed.append(url)
        return url

    def public_url(self, key):
        return f"https://cdn.example/{key}"

    def list_keys(self, prefix=""):
        return sorted(key for key in self.objects if key.startswith(prefix))


def _blog(user, *, public=False, status="completed"):
    job_id = uuid4().hex
    storage_service.write_blog(user.id or 0, job_id, "# Body\n\n![x](/api/v1/assets/%s/one.png)" % job_id)
    storage_service.write_image_bytes(user.id or 0, job_id, "one.png", b"png-bytes")
    with next(get_session()) as session:
        blog = Blog(
            job_id=job_id,
            user_id=user.id or 0,
            topic="Storage",
            title="Storage",
            status=status,
            is_public=public,
        )
        session.add(blog)
        session.commit()
        session.refresh(blog)
        return blog


def test_local_asset_route_allows_owner_and_signed_url(client, monkeypatch, tmp_path):
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    owner = create_user()
    blog = _blog(owner)

    assert client.get(f"/api/v1/assets/{blog.job_id}/one.png").status_code == 404
    owner_response = client.get(
        f"/api/v1/assets/{blog.job_id}/one.png",
        headers=auth_headers(owner),
    )
    assert owner_response.status_code == 200
    assert owner_response.content == b"png-bytes"

    signed = storage_service.signed_asset_url(owner.id or 0, blog.job_id, "one.png", expires_seconds=60)
    query = parse_qs(urlparse(signed).query)
    signed_response = client.get(
        f"/api/v1/assets/{blog.job_id}/one.png"
        f"?expires={query['expires'][0]}&signature={query['signature'][0]}"
    )
    assert signed_response.status_code == 200

    expired = client.get(
        f"/api/v1/assets/{blog.job_id}/one.png?expires=1&signature=bad"
    )
    assert expired.status_code == 404


def test_shared_and_object_storage_assets_redirect(client, monkeypatch):
    adapter = MemoryStorage()
    storage_service.set_adapter(adapter)
    owner = create_user()
    blog = _blog(owner)

    private = client.get(
        f"/api/v1/assets/{blog.job_id}/one.png",
        headers=auth_headers(owner),
        follow_redirects=False,
    )
    assert private.status_code == 307
    assert private.headers["location"].startswith("https://signed.example/")

    client.post(
        f"/api/v1/blogs/{blog.job_id}/share",
        headers=auth_headers(owner),
    )
    with next(get_session()) as session:
        asset = session.exec(
            select(Asset).where(Asset.job_id == blog.job_id)
        ).first()
    assert asset.visibility == "public"

    public = client.get(
        f"/api/v1/assets/{blog.job_id}/one.png",
        follow_redirects=False,
    )
    assert public.status_code == 307
    assert public.headers["location"].startswith("https://cdn.example/")


def test_publish_rewrites_asset_urls_to_signed_urls(client, monkeypatch, tmp_path):
    from app.services.publishing_content import prepare_content

    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    owner = create_user()
    blog = _blog(owner)

    with next(get_session()) as session:
        rewritten = prepare_content(
            f"![x](/api/v1/assets/{blog.job_id}/one.png)",
            blog,
            session,
            backend_url="https://api.example",
        )

    assert "signature=" in rewritten
    assert "](" + "https://api.example/api/v1/assets/" in rewritten
