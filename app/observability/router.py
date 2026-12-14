"""Prometheus scrape endpoint."""

from __future__ import annotations

import asyncio
import hmac

from fastapi import APIRouter, HTTPException, Request, Response

from ..container import get_container
from ..settings import get_settings
from .metrics import CONTENT_TYPE_LATEST, render_metrics, set_queue_stats

router = APIRouter(tags=["Observability"])
settings = get_settings()


def _authorize_metrics(request: Request) -> None:
    expected = settings.metrics_token
    if not expected:
        return
    supplied = request.headers.get("Authorization", "")
    prefix = "Bearer "
    token = supplied[len(prefix) :] if supplied.startswith(prefix) else ""
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=403, detail="Metrics access denied.")


@router.get("/metrics", include_in_schema=False)
async def metrics(request: Request) -> Response:
    if not settings.metrics_enabled:
        raise HTTPException(status_code=404, detail="Metrics are disabled.")
    _authorize_metrics(request)

    if settings.use_durable_jobs:
        try:
            depth, oldest_age = await asyncio.wait_for(
                get_container().queue.stats(),
                timeout=2,
            )
            set_queue_stats(depth, oldest_age)
        except Exception:
            set_queue_stats(0, 0.0)

    return Response(
        content=render_metrics(),
        media_type=CONTENT_TYPE_LATEST,
    )
