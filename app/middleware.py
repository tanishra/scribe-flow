"""HTTP middleware shared by the API."""

from __future__ import annotations

import re
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .services.logging_service import (
    job_id_ctx,
    request_id_ctx,
    route_ctx,
    status_ctx,
    user_id_ctx,
)

_MAX_BODY = b'{"detail":"Request body too large."}'

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def get_request_id() -> str:
    return request_id_ctx.get()


class RequestIDMiddleware:
    """Attach a request ID to every HTTP request and response.

    Implemented as pure ASGI middleware so streaming responses (SSE) keep the
    request context for their full lifetime. The ID is accepted from
    ``X-Request-ID`` only when it is short and safe; otherwise a new UUID is
    generated.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = ""
        for key, value in scope.get("headers", []):
            if key.lower() == b"x-request-id":
                incoming = value.decode("latin-1")
                break

        request_id = incoming if _REQUEST_ID_RE.match(incoming) else str(uuid.uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        token = request_id_ctx.set(request_id)
        user_token = user_id_ctx.set("-")
        job_token = job_id_ctx.set("-")
        route_token = route_ctx.set("-")
        status_token = status_ctx.set("-")

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("latin-1")))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            status_ctx.reset(status_token)
            route_ctx.reset(route_token)
            job_id_ctx.reset(job_token)
            user_id_ctx.reset(user_token)
            request_id_ctx.reset(token)


class RequestSizeLimitMiddleware:
    """Reject declared request bodies larger than the configured limit."""

    def __init__(self, app: ASGIApp, max_bytes: int = 10 * 1024 * 1024) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            for key, value in scope.get("headers", []):
                if key.lower() == b"content-length":
                    try:
                        length = int(value)
                    except ValueError:
                        break
                    if length > self.max_bytes:
                        await send(
                            {
                                "type": "http.response.start",
                                "status": 413,
                                "headers": [
                                    (b"content-type", b"application/json"),
                                    (b"content-length", str(len(_MAX_BODY)).encode()),
                                ],
                            }
                        )
                        await send({"type": "http.response.body", "body": _MAX_BODY})
                        return

        await self.app(scope, receive, send)
