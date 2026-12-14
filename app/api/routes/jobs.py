"""Job creation, cancellation, status streaming, and event replay routes."""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from ...application.errors import NotFoundError
from ...database import get_session
from ...dependencies import get_current_user, get_current_user_optional
from ...domain.jobs import JobStatus, is_terminal
from ...modules.generation import CancelJob, GenerateBlog
from ...observability.metrics import record_sse
from ...ports.queue import QueueUnavailable
from ...rate_limit import limiter
from ...schemas.db_models import User
from ...schemas.events import JobEventOut
from ...services import job_service
from ...services.auth_service import decode_stream_token
from ...services.credit_service import InsufficientCredits
from ...services.logging_service import logger
from ...settings import get_settings
from ...utils.time import utcnow
from .. import runtime
from ..dto import BlogRequest, JobCancelledResponse, JobCreatedResponse
from ..helpers import get_blog
from ..inprocess import generate_blog_task_streaming

router = APIRouter()
settings = get_settings()

_TERMINAL_EVENT_TYPES = {"job_completed", "job_failed", "job_cancelled"}
_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _terminal_status(job_id: str) -> str | None:
    with next(get_session()) as session:
        job = job_service.get_job(session, job_id)
        if job:
            return job.status if is_terminal(job.status) else None
        blog = get_blog(session, job_id)
        if not blog:
            return "failed"
        if blog.status == "completed":
            return JobStatus.SUCCEEDED.value
        if blog.status == "failed":
            return JobStatus.FAILED.value
        if blog.status == "abandoned":
            return JobStatus.CANCELLED.value
        return None


def _event_payload(event) -> dict:
    try:
        payload = json.loads(event.payload_json or "{}")
    except (TypeError, ValueError):
        payload = {}
    return payload if isinstance(payload, dict) else {"value": payload}


def _event_out(event) -> JobEventOut:
    return JobEventOut(
        id=event.id or 0,
        job_id=event.job_id,
        seq=event.seq,
        type=event.type,
        payload=_event_payload(event),
        created_at=event.created_at,
    )


def _sse_event(event) -> str:
    return (
        f"id: {event.seq}\n"
        f"event: {event.type}\n"
        f"data: {json.dumps(_event_payload(event))}\n\n"
    )


def _cursor(after: int, last_event_id: str | None) -> int:
    try:
        header_cursor = int(last_event_id or 0)
    except (TypeError, ValueError):
        header_cursor = 0
    return max(after, header_cursor, 0)


def _authorize_stream(
    job_id: str,
    token: str | None,
    current_user: User | None,
    session: Session,
) -> None:
    blog = get_blog(session, job_id)
    if not blog:
        raise HTTPException(status_code=404, detail="Job not found.")

    claims = decode_stream_token(token) if token else None
    if claims:
        if claims.get("job_id") != job_id:
            raise HTTPException(status_code=401, detail="Invalid stream token.")
        if str(blog.user_id) != str(claims.get("sub")):
            raise HTTPException(status_code=404, detail="Job not found.")
        return

    if current_user:
        if blog.user_id == current_user.id or current_user.is_admin:
            return
        raise HTTPException(status_code=404, detail="Job not found.")

    raise HTTPException(status_code=401, detail="Authentication required.")


async def _event_generator(job_id: str, cursor: int, request: Request):
    record_sse("started")
    try:
        async for event in _event_generator_inner(job_id, cursor, request):
            yield event
    except Exception:
        record_sse("failed")
        raise
    finally:
        record_sse("closed")


async def _event_generator_inner(job_id: str, cursor: int, request: Request):
    last_ping = asyncio.get_running_loop().time()
    yield "retry: 2000\n\n"
    while True:
        events = await runtime.get_container().events.list_after(
            job_id,
            cursor,
            limit=200,
        )
        for event in events:
            cursor = event.seq
            yield _sse_event(event)
            if event.type in _TERMINAL_EVENT_TYPES:
                return

        status = await asyncio.to_thread(_terminal_status, job_id)
        if status:
            yield (
                "event: end\n"
                f"data: {json.dumps({'status': status, 'cursor': cursor})}\n\n"
            )
            return

        if await request.is_disconnected():
            return

        now = asyncio.get_running_loop().time()
        if now - last_ping >= 15:
            yield (
                "event: ping\n"
                f"data: {json.dumps({'time': utcnow().isoformat(), 'cursor': cursor})}\n\n"
            )
            last_ping = now

        await asyncio.sleep(0.75)


@router.get("/jobs/{job_id}/events", response_model=list[JobEventOut])
async def list_job_events(
    job_id: str,
    after: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    blog = get_blog(session, job_id)
    if not blog or (blog.user_id != current_user.id and not current_user.is_admin):
        raise HTTPException(status_code=404, detail="Job not found.")
    events = await runtime.get_container().events.list_after(
        job_id,
        after,
        limit,
    )
    return [_event_out(event) for event in events]


@router.get("/jobs/{job_id}/stream")
async def stream_job_events_v2(
    request: Request,
    job_id: str,
    token: str | None = None,
    after: int = Query(0, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    current_user: User | None = Depends(get_current_user_optional),
    session: Session = Depends(get_session),
):
    """Cookie or token authenticated SSE backed by the Postgres event log."""
    _authorize_stream(job_id, token, current_user, session)
    return StreamingResponse(
        _event_generator(job_id, _cursor(after, last_event_id), request),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


@router.get("/stream/{job_id}")
async def stream_job_events(
    request: Request,
    job_id: str,
    token: str,
    after: int = Query(0, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    current_user: User | None = Depends(get_current_user_optional),
    session: Session = Depends(get_session),
):
    """Deprecated token-in-query SSE endpoint, retained for one release."""
    _authorize_stream(job_id, token, current_user, session)
    return StreamingResponse(
        _event_generator(job_id, _cursor(after, last_event_id), request),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


@router.post(
    "/cancel/{job_id}",
    response_model=JobCancelledResponse,
)
async def cancel_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Cancel a queued/running job and refund its credit exactly once."""

    def cancel_local(target: str) -> bool:
        if target not in runtime.running_tasks:
            return False
        runtime.running_tasks[target].cancel()
        return True

    try:
        message = await CancelJob(
            session,
            current_user,
            runtime.get_container().events,
            cancel_local=cancel_local,
        ).execute(job_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {"status": "cancelled", "message": message}


@router.post(
    "/jobs",
    response_model=JobCreatedResponse,
    status_code=202,
)
@router.post(
    "/generate",
    response_model=JobCreatedResponse,
    status_code=202,
)
@limiter.limit("5/minute")
async def create_blog_job(
    request: Request,
    blog_req: BlogRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if idempotency_key and len(idempotency_key) > 200:
        raise HTTPException(status_code=400, detail="Idempotency-Key is too long.")

    logger.info(
        "--- API REQUEST --- User ID: %s | Topic: %s | Tone: %s",
        current_user.id,
        blog_req.topic,
        blog_req.tone,
    )

    def schedule_legacy(
        job_id: str,
        topic: str,
        tone: str,
        user_id: int,
    ) -> None:
        task = asyncio.create_task(
            generate_blog_task_streaming(job_id, topic, tone, user_id)
        )
        runtime.running_tasks[job_id] = task

    try:
        result = await GenerateBlog(
            session,
            current_user,
            runtime.get_container().queue,
            settings=settings,
            schedule_legacy=schedule_legacy,
        ).execute(
            blog_req.topic,
            blog_req.tone,
            idempotency_key,
        )
    except InsufficientCredits as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except QueueUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "The job was accepted but the worker queue is unavailable. "
                "Retry with the same Idempotency-Key."
            ),
        ) from exc

    return asdict(result)
