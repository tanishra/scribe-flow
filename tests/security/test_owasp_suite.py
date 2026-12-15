"""Cross-cutting OWASP-style security checks for the release."""

from uuid import uuid4

import pytest

from app.database import get_session
from app.schemas.db_models import Blog, Publication
from app.services import storage_service
from tests.helpers import auth_headers, create_user


def _completed_blog(user, *, public: bool = False, content: str = "# Body"):
    job_id = f"sec-{uuid4().hex}"
    storage_service.write_blog(user.id or 0, job_id, content)
    with next(get_session()) as session:
        blog = Blog(
            job_id=job_id,
            user_id=user.id,
            topic="Security",
            title="Security",
            status="completed",
            is_public=public,
            slug=job_id,
        )
        session.add(blog)
        session.commit()
        session.refresh(blog)
        return blog


@pytest.mark.parametrize(
    ("method", "route"),
    [
        ("get", "/api/v1/auth/me"),
        ("get", "/api/v1/auth/sessions"),
        ("get", "/api/v1/admin/stats"),
        ("get", "/api/v1/admin/usage"),
        ("get", "/api/v1/history"),
        ("post", "/api/v1/generate"),
    ],
)
def test_protected_routes_require_authentication(client, method, route) -> None:
    response = getattr(client, method)(route)
    assert response.status_code in {401, 403, 422}


def test_cross_user_access_is_denied_for_blog_job_asset_and_publish(client) -> None:
    owner = create_user()
    attacker = create_user()
    blog = _completed_blog(owner)
    storage_service.write_image_bytes(
        owner.id or 0,
        blog.job_id,
        "secret.png",
        b"png",
    )
    with next(get_session()) as session:
        publication = Publication(
            user_id=owner.id,
            blog_id=blog.id or 0,
            job_id=blog.job_id,
            platform="devto",
            status="dead_letter",
            idempotency_key=f"sec:{uuid4().hex}",
            content_version="v1",
            attempts=1,
            max_attempts=1,
        )
        session.add(publication)
        session.commit()
        session.refresh(publication)
        publication_id = publication.id

    headers = auth_headers(attacker)
    checks = [
        client.get(f"/api/v1/blogs/{blog.job_id}/content", headers=headers),
        client.get(f"/api/v1/jobs/{blog.job_id}/events", headers=headers),
        client.get(f"/api/v1/assets/{blog.job_id}/secret.png", headers=headers),
        client.post(f"/api/v1/publish/devto/{blog.job_id}", headers=headers),
        client.get(f"/api/v1/publish/status/{blog.job_id}", headers=headers),
        client.post(
            f"/api/v1/publish/publications/{publication_id}/retry",
            headers=headers,
        ),
    ]
    assert [response.status_code for response in checks] == [404] * len(checks)


def test_asset_path_traversal_is_rejected(client) -> None:
    owner = create_user()
    blog = _completed_blog(owner, public=True)
    headers = auth_headers(owner)

    for filename in (
        "..%2F..%2Fapp.log",
        "..%2f..%2fapp.log",
        "%2e%2e%2f%2e%2e%2fapp.log",
    ):
        response = client.get(
            f"/api/v1/assets/{blog.job_id}/{filename}",
            headers=headers,
        )
        assert response.status_code in {400, 404}
        assert b"Traceback" not in response.content


def test_public_render_sanitizes_xss_and_sets_csp(client) -> None:
    owner = create_user()
    blog = _completed_blog(
        owner,
        public=True,
        content=(
            "# Hello\n\n"
            "<script>alert('xss')</script>\n"
            "<img src=x onerror=\"alert(1)\">\n"
            "[link](javascript:alert(1))"
        ),
    )

    response = client.get(f"/api/v1/public/render/{blog.job_id}")

    assert response.status_code == 200
    body = response.text
    assert "<script>alert" not in body
    assert "onerror" not in body
    assert "javascript:alert" not in body
    csp = response.headers["Content-Security-Policy"]
    assert "default-src 'none'" in csp
    assert "frame-ancestors 'none'" in csp


def test_security_headers_are_present(client) -> None:
    response = client.get("/healthz")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "geolocation=()" in response.headers["Permissions-Policy"]


def test_rate_limit_blocks_repeated_otp_requests(client) -> None:
    payload = {"identifier": f"rate-{uuid4().hex}@example.com"}
    statuses = [
        client.post("/api/v1/auth/send-otp", json=payload).status_code
        for _ in range(12)
    ]
    assert 429 in statuses


def test_payment_order_ignores_client_supplied_amount(client) -> None:
    user = create_user()
    response = client.post(
        "/api/v1/payment/create-order",
        json={"plan": "premium", "amount": 1},
        headers=auth_headers(user),
    )
    assert response.status_code in {200, 400, 503}
    if response.status_code == 200:
        assert response.json()["amount"] > 1


def test_profile_response_does_not_expose_secrets(client) -> None:
    user = create_user()
    response = client.get("/api/v1/auth/me", headers=auth_headers(user))
    assert response.status_code == 200
    serialized = response.text.lower()
    for forbidden in (
        "password",
        "encrypted_secret",
        "refresh_token",
        "openai_api_key",
        "razorpay_key_secret",
    ):
        assert forbidden not in serialized


def test_public_blog_requires_explicit_share(client) -> None:
    owner = create_user()
    blog = _completed_blog(owner, public=False)
    assert client.get(f"/api/v1/public/blogs/{blog.job_id}").status_code == 404
    assert client.get(f"/api/v1/public/render/{blog.job_id}").status_code == 404


def test_dockerignore_keeps_secrets_out_of_image() -> None:
    from pathlib import Path

    ignored = {
        line.strip().rstrip("/")
        for line in Path(".dockerignore").read_text().splitlines()
        if line.strip()
    }
    for entry in (".env", ".git", "outputs", "database.db", "*.log"):
        assert entry in ignored


def test_vercel_headers_include_csp_and_hsts() -> None:
    import json
    from pathlib import Path

    config = json.loads(Path("frontend-react/vercel.json").read_text())
    headers = {
        item["key"]: item["value"]
        for item in config["headers"][0]["headers"]
    }
    assert "Content-Security-Policy" in headers
    assert "Strict-Transport-Security" in headers
    assert headers["X-Content-Type-Options"] == "nosniff"


def test_frontend_has_no_active_localstorage_token_write() -> None:
    from pathlib import Path

    source = Path(
        "frontend-react/src/contexts/AuthContext.tsx"
    ).read_text()
    assert "localStorage.setItem" not in source
    assert "localStorage.getItem" not in source
