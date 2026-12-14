from datetime import timedelta
from http.cookies import SimpleCookie

from app.database import get_session
from app.schemas.db_models import AuthSession, User
from app.services import session_service
from app.services.auth_service import create_access_token
from app.utils.time import utcnow
from tests.helpers import (
    auth_headers,
    authenticate_client,
    create_session_for,
    create_user,
)


def _get_session(session_id: str) -> AuthSession | None:
    with next(get_session()) as session:
        return session.get(AuthSession, session_id)


def test_access_token_expiry_is_rejected(client) -> None:
    user = create_user()
    auth_session, _ = create_session_for(user)
    expired = create_access_token(
        {
            "sub": str(user.id),
            "sid": auth_session.id,
            "type": "access",
        },
        expires_delta=timedelta(seconds=-1),
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired}"},
    )

    assert response.status_code == 401


def test_refresh_rotation_invalidates_the_old_token(client) -> None:
    user = create_user()
    _, old_refresh = authenticate_client(client, user)

    refreshed = client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    cookies = SimpleCookie()
    for header in refreshed.headers.get_list("set-cookie"):
        cookies.load(header)
    new_refresh = cookies[session_service.REFRESH_COOKIE_NAME].value
    assert new_refresh
    assert new_refresh != old_refresh

    client.cookies.clear()
    client.cookies.set(
        session_service.REFRESH_COOKIE_NAME,
        old_refresh,
        path=session_service.REFRESH_COOKIE_PATH,
    )
    replay = client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401


def test_logout_revokes_the_session(client) -> None:
    user = create_user()
    auth_session, refresh_token = authenticate_client(client, user)

    response = client.post("/api/v1/auth/logout")
    assert response.status_code == 200

    stored = _get_session(auth_session.id)
    assert stored is not None
    assert stored.revoked_at is not None
    assert stored.refresh_token_hash != refresh_token
    assert refresh_token not in stored.refresh_token_hash

    client.cookies.set(
        session_service.REFRESH_COOKIE_NAME,
        refresh_token,
        path=session_service.REFRESH_COOKIE_PATH,
    )
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_deactivated_user_cannot_refresh(client) -> None:
    user = create_user()
    auth_session, _ = authenticate_client(client, user)

    with next(get_session()) as session:
        stored_user = session.get(User, user.id)
        stored_user.is_active = False
        session.add(stored_user)
        session.commit()

    response = client.post("/api/v1/auth/refresh")

    assert response.status_code == 401
    assert _get_session(auth_session.id).revoked_at is not None


def test_revoked_session_access_token_is_rejected(client) -> None:
    user = create_user()
    auth_session, _ = create_session_for(user)
    access_token = session_service.issue_access_token(user.id or 0, auth_session.id)

    with next(get_session()) as session:
        session_service.revoke_session(session, auth_session)

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 401


def test_session_list_marks_current_and_revokes_another(client) -> None:
    user = create_user()
    current, _ = authenticate_client(client, user)
    other, _ = create_session_for(user)

    listed = client.get("/api/v1/auth/sessions")
    assert listed.status_code == 200
    sessions = listed.json()
    by_id = {item["id"]: item for item in sessions}
    assert by_id[current.id]["current"] is True
    assert by_id[other.id]["current"] is False

    revoked = client.delete(f"/api/v1/auth/sessions/{other.id}")
    assert revoked.status_code == 200
    assert _get_session(other.id).revoked_at is not None


def test_cannot_revoke_another_users_session(client) -> None:
    owner = create_user()
    intruder = create_user()
    owner_session, _ = create_session_for(owner)
    authenticate_client(client, intruder)

    response = client.delete(f"/api/v1/auth/sessions/{owner_session.id}")

    assert response.status_code == 404
    assert _get_session(owner_session.id).revoked_at is None


def test_admin_deactivation_revokes_all_sessions(client) -> None:
    admin = create_user(is_admin=True)
    user = create_user()
    first, _ = create_session_for(user)
    second, _ = create_session_for(user)

    response = client.delete(
        f"/api/v1/admin/users/{user.id}",
        headers=auth_headers(admin),
    )
    assert response.status_code == 200

    assert _get_session(first.id).revoked_at is not None
    assert _get_session(second.id).revoked_at is not None


def test_login_cookies_are_http_only_and_same_site(client, monkeypatch) -> None:
    from app.routers import auth as auth_router

    async def fake_send(receiver: str, code: str) -> bool:
        return True

    monkeypatch.setattr(auth_router, "send_email_otp", fake_send)
    monkeypatch.setattr(auth_router, "generate_otp_code", lambda: "123456")
    email = f"session-{utcnow().timestamp()}@example.com"

    assert client.post("/api/v1/auth/send-otp", json={"identifier": email}).status_code == 200
    verified = client.post(
        "/api/v1/auth/verify-otp",
        json={"identifier": email, "code": "123456"},
    )
    assert verified.status_code == 200

    cookies = verified.headers.get_list("set-cookie")
    assert any(session_service.ACCESS_COOKIE_NAME in value for value in cookies)
    assert any(session_service.REFRESH_COOKIE_NAME in value for value in cookies)
    assert all("HttpOnly" in value for value in cookies)
    assert all("SameSite=lax" in value for value in cookies)
