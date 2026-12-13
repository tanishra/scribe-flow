import io

from PIL import Image

from tests.helpers import auth_headers, create_user


def _png_bytes() -> bytes:
    image = Image.new("RGB", (16, 16), "red")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_valid_profile_image_is_reencoded_to_webp(client):
    user = create_user()
    response = client.post(
        "/api/v1/auth/profile-image",
        headers=auth_headers(user),
        files={"file": ("avatar.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 200
    assert response.json()["profile_image"].endswith(".webp")


def test_svg_and_html_uploads_are_rejected(client):
    user = create_user()
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    response = client.post(
        "/api/v1/auth/profile-image",
        headers=auth_headers(user),
        files={"file": ("avatar.svg", svg, "image/svg+xml")},
    )
    assert response.status_code == 400


def test_oversized_profile_image_is_rejected(client, monkeypatch):
    from app.routers import auth as auth_router

    monkeypatch.setattr(auth_router, "MAX_PROFILE_BYTES", 10)
    user = create_user()
    response = client.post(
        "/api/v1/auth/profile-image",
        headers=auth_headers(user),
        files={"file": ("avatar.png", b"x" * 20, "image/png")},
    )
    assert response.status_code == 413
