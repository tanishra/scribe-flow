import json
from uuid import uuid4

import pytest

from app.database import get_session
from app.schemas.db_models import Blog
from app.services import storage_service
from app.services.auth_service import create_stream_token
from tests.helpers import auth_headers, create_user


@pytest.fixture()
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    return tmp_path


def _create_blog(user, *, content="# Hello\n\nBody.", title="A Blog", is_public=False):
    job_id = str(uuid4())
    storage_service.write_blog(user.id or 0, job_id, content)
    with next(get_session()) as session:
        blog = Blog(
            job_id=job_id,
            user_id=user.id or 0,
            topic="topic",
            title=title,
            status="completed",
            download_url=f"/api/v1/blogs/{job_id}/content",
            images_json="[]",
            is_public=is_public,
        )
        session.add(blog)
        session.commit()
        session.refresh(blog)
        return blog


def test_owner_can_read_blog_content(client, storage):
    user = create_user()
    blog = _create_blog(user)

    response = client.get(
        f"/api/v1/blogs/{blog.job_id}/content",
        headers=auth_headers(user),
    )

    assert response.status_code == 200
    assert response.text == "# Hello\n\nBody."


def test_non_owner_and_anonymous_cannot_read_content(client, storage):
    owner = create_user()
    other = create_user()
    blog = _create_blog(owner)

    other_response = client.get(
        f"/api/v1/blogs/{blog.job_id}/content",
        headers=auth_headers(other),
    )
    anonymous_response = client.get(f"/api/v1/blogs/{blog.job_id}/content")

    assert other_response.status_code == 404
    assert anonymous_response.status_code == 401


def test_owner_can_update_content_but_other_cannot(client, storage):
    owner = create_user()
    other = create_user()
    blog = _create_blog(owner)

    denied = client.patch(
        f"/api/v1/blogs/{blog.job_id}",
        headers=auth_headers(other),
        json={"content": "# Hacked"},
    )
    allowed = client.patch(
        f"/api/v1/blogs/{blog.job_id}",
        headers=auth_headers(owner),
        json={"content": "# Updated\n\nNew body."},
    )

    assert denied.status_code == 404
    assert allowed.status_code == 200
    assert storage_service.read_blog(owner.id or 0, blog.job_id).startswith("# Updated")


def test_private_blog_is_not_public_until_shared(client, storage):
    owner = create_user()
    blog = _create_blog(owner)

    private = client.get(f"/api/v1/public/blogs/{blog.job_id}")
    assert private.status_code == 404

    other = create_user()
    denied_share = client.post(
        f"/api/v1/blogs/{blog.job_id}/share",
        headers=auth_headers(other),
    )
    assert denied_share.status_code == 404

    shared = client.post(
        f"/api/v1/blogs/{blog.job_id}/share",
        headers=auth_headers(owner),
    )
    assert shared.status_code == 200
    assert shared.json()["is_public"] is True

    public = client.get(f"/api/v1/public/blogs/{blog.job_id}")
    assert public.status_code == 200
    assert public.json()["content"].startswith("# Hello")

    unshared = client.delete(
        f"/api/v1/blogs/{blog.job_id}/share",
        headers=auth_headers(owner),
    )
    assert unshared.status_code == 200
    assert client.get(f"/api/v1/public/blogs/{blog.job_id}").status_code == 404


def test_public_render_sanitizes_html_and_escapes_title(client, storage):
    owner = create_user()
    blog = _create_blog(
        owner,
        title="<script>alert('title')</script>",
        content=(
            "# Safe\n\n"
            "<script>alert('body')</script>\n\n"
            '<img src="/api/v1/assets/job/file.png" onerror="alert(1)">'
        ),
        is_public=True,
    )

    response = client.get(f"/api/v1/public/render/{blog.job_id}")

    assert response.status_code == 200
    assert "<script>alert('body')</script>" not in response.text
    assert "<script>alert('title')</script>" not in response.text
    assert "onerror" not in response.text
    assert "&lt;script&gt;" in response.text
    assert "Content-Security-Policy" in response.headers
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]


def test_assets_are_owner_or_public_and_not_public_before_share(client, storage):
    owner = create_user()
    other = create_user()
    blog = _create_blog(owner)
    storage_service.write_image_bytes(
        owner.id or 0,
        blog.job_id,
        "image.png",
        b"\x89PNG\r\n\x1a\nfake",
    )

    owner_response = client.get(
        f"/api/v1/assets/{blog.job_id}/image.png",
        headers=auth_headers(owner),
    )
    other_response = client.get(
        f"/api/v1/assets/{blog.job_id}/image.png",
        headers=auth_headers(other),
    )
    anonymous_response = client.get(f"/api/v1/assets/{blog.job_id}/image.png")

    assert owner_response.status_code == 200
    assert owner_response.headers["content-type"].startswith("image/png")
    assert other_response.status_code == 404
    assert anonymous_response.status_code == 404

    client.post(
        f"/api/v1/blogs/{blog.job_id}/share",
        headers=auth_headers(owner),
    )
    public_response = client.get(f"/api/v1/assets/{blog.job_id}/image.png")
    assert public_response.status_code == 200


def test_status_endpoint_requires_owner(client, storage):
    owner = create_user()
    other = create_user()
    blog = _create_blog(owner)

    assert client.get(f"/api/v1/status/{blog.job_id}").status_code == 401
    assert (
        client.get(
            f"/api/v1/status/{blog.job_id}",
            headers=auth_headers(other),
        ).status_code
        == 404
    )
    owner_response = client.get(
        f"/api/v1/status/{blog.job_id}",
        headers=auth_headers(owner),
    )
    assert owner_response.status_code == 200
    assert owner_response.json()["is_public"] is False


def test_stream_requires_matching_token(client, storage):
    owner = create_user()
    other = create_user()
    blog = _create_blog(owner)

    missing = client.get(f"/api/v1/jobs/{blog.job_id}/stream")
    invalid = client.get(f"/api/v1/jobs/{blog.job_id}/stream?token=bad")
    wrong_user = client.get(
        f"/api/v1/jobs/{blog.job_id}/stream?token={create_stream_token(blog.job_id, other.id or 0)}"
    )

    assert missing.status_code == 401
    assert invalid.status_code == 401
    assert wrong_user.status_code == 404


def test_public_render_includes_json_ld_schema(client, storage):
    owner = create_user()
    blog = _create_blog(owner, is_public=True)
    with next(get_session()) as session:
        stored = session.get(Blog, blog.id)
        stored.seo_json = json.dumps(
            {
                "schema_markup": {
                    "@context": "https://schema.org",
                    "@type": "Article",
                    "headline": "A Blog",
                }
            }
        )
        session.add(stored)
        session.commit()

    response = client.get(f"/api/v1/public/render/{blog.job_id}")

    assert response.status_code == 200
    assert "application/ld+json" in response.text
    assert '"@type": "Article"' in response.text


def test_job_status_includes_quality_and_slug(client, storage):
    owner = create_user()
    blog = _create_blog(owner)
    with next(get_session()) as session:
        stored = session.get(Blog, blog.id)
        stored.slug = "quality-post"
        stored.quality_json = json.dumps({"duplication": 0.0})
        session.add(stored)
        session.commit()

    response = client.get(
        f"/api/v1/status/{blog.job_id}",
        headers=auth_headers(owner),
    )

    assert response.status_code == 200
    assert response.json()["slug"] == "quality-post"
    assert response.json()["quality"]["duplication"] == 0.0
