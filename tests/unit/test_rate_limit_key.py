from uuid import uuid4

from starlette.requests import Request

from app.rate_limit import rate_limit_key
from app.services.auth_service import create_access_token


def _request(headers: list[tuple[bytes, bytes]] | None = None) -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": headers or [],
            "client": ("203.0.113.9", 1234),
        }
    )


def test_authenticated_requests_use_user_key():
    token = create_access_token({"sub": "42"})
    request = _request([(b"authorization", f"Bearer {token}".encode())])
    assert rate_limit_key(request) == "user:42"


def test_anonymous_requests_use_peer_address():
    request = _request()
    assert rate_limit_key(request) == "ip:203.0.113.9"


def test_invalid_token_falls_back_to_ip():
    token = f"bad-{uuid4().hex}"
    request = _request([(b"authorization", f"Bearer {token}".encode())])
    assert rate_limit_key(request) == "ip:203.0.113.9"
