from datetime import datetime, timedelta
from uuid import uuid4

from app.database import get_session
from app.routers import auth as auth_router
from app.schemas.db_models import OTP
from app.services.auth_service import hash_otp


def _email() -> str:
    return f"otp-{uuid4().hex}@example.com"


def test_otp_send_and_verify(monkeypatch, client):
    email = _email()

    async def fake_send(receiver: str, code: str) -> bool:
        return True

    monkeypatch.setattr(auth_router, "send_email_otp", fake_send)
    monkeypatch.setattr(auth_router, "generate_otp_code", lambda: "123456")

    sent = client.post("/api/v1/auth/send-otp", json={"identifier": email})
    assert sent.status_code == 200

    verified = client.post(
        "/api/v1/auth/verify-otp",
        json={"identifier": email, "code": "123456"},
    )
    assert verified.status_code == 200
    assert verified.json()["access_token"]


def test_otp_identifier_is_case_insensitive(monkeypatch, client):
    email = _email()

    async def fake_send(receiver: str, code: str) -> bool:
        assert receiver == email
        return True

    monkeypatch.setattr(auth_router, "send_email_otp", fake_send)
    monkeypatch.setattr(auth_router, "generate_otp_code", lambda: "123456")

    sent = client.post(
        "/api/v1/auth/send-otp",
        json={"identifier": email.upper()},
    )
    assert sent.status_code == 200

    verified = client.post(
        "/api/v1/auth/verify-otp",
        json={"identifier": email.upper(), "code": "123456"},
    )
    assert verified.status_code == 200


def test_otp_send_limit_per_email(monkeypatch, client):
    email = _email()

    async def fake_send(receiver: str, code: str) -> bool:
        return True

    monkeypatch.setattr(auth_router, "send_email_otp", fake_send)
    monkeypatch.setattr(auth_router, "generate_otp_code", lambda: "123456")

    for _ in range(3):
        assert (
            client.post("/api/v1/auth/send-otp", json={"identifier": email}).status_code
            == 200
        )

    limited = client.post("/api/v1/auth/send-otp", json={"identifier": email})
    assert limited.status_code == 429


def test_otp_attempt_lockout(client):
    email = _email()
    with next(get_session()) as session:
        session.add(
            OTP(
                identifier=email,
                code=hash_otp("123456"),
                attempts=0,
                send_count=1,
                window_started_at=datetime.utcnow(),
                expires_at=datetime.utcnow() + timedelta(minutes=5),
            )
        )
        session.commit()

    for _ in range(5):
        response = client.post(
            "/api/v1/auth/verify-otp",
            json={"identifier": email, "code": "000000"},
        )
        assert response.status_code == 400

    locked = client.post(
        "/api/v1/auth/verify-otp",
        json={"identifier": email, "code": "123456"},
    )
    assert locked.status_code == 429


def test_expired_otp_is_rejected(client):
    email = _email()
    with next(get_session()) as session:
        session.add(
            OTP(
                identifier=email,
                code=hash_otp("123456"),
                attempts=0,
                send_count=1,
                window_started_at=datetime.utcnow() - timedelta(minutes=10),
                expires_at=datetime.utcnow() - timedelta(minutes=1),
            )
        )
        session.commit()

    response = client.post(
        "/api/v1/auth/verify-otp",
        json={"identifier": email, "code": "123456"},
    )
    assert response.status_code == 400
