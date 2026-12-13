from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.middleware import RequestSizeLimitMiddleware


def _app(max_bytes: int) -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestSizeLimitMiddleware, max_bytes=max_bytes)

    @app.post("/echo")
    async def echo(body: dict):
        return body

    return app


def test_large_declared_body_is_rejected():
    client = TestClient(_app(max_bytes=10))
    response = client.post("/echo", content=b'{"a": "1234567890"}')
    assert response.status_code == 413


def test_small_body_passes_through():
    client = TestClient(_app(max_bytes=100))
    response = client.post("/echo", json={"ok": True})
    assert response.status_code == 200
