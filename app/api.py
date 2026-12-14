import asyncio
import html
import json
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import markdown
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlmodel import Session, select

from .database import create_db_and_tables, get_session
from .dependencies import (
    get_current_user,
    get_current_user_optional,
    get_owned_blog,
)
from .health import router as health_router

# Internal package imports
from .middleware import RequestIDMiddleware, RequestSizeLimitMiddleware
from .migrate import run_migrations
from .rate_limit import limiter
from .routers import admin, auth, payment, publish, support
from .schemas.db_models import Blog, User
from .services import generation_service, job_service, queue_service, storage_service
from .services.auth_service import create_stream_token, decode_stream_token
from .services.content_safety import sanitize_html
from .services.generation_service import GenerationCancelled
from .services.logging_service import logger
from .settings import get_settings

settings = get_settings()

# --- Security & Rate Limiting ---
generation_semaphore = asyncio.Semaphore(2)

# Global task tracker to allow cancellation
# Maps job_id -> asyncio.Task
running_tasks: Dict[str, asyncio.Task] = {}

# Initialize FastAPI app
app = FastAPI(
    title="AuthoGraph AI API",
    description="A production-grade API for generating high-impact blogs using LangGraph and AI agents.",
    version="1.0.0"
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# --- DEBUG LOGGER ---
@app.middleware("http")
async def log_requests(request: Request, call_next):
    # Log the path only; query strings can contain short-lived stream tokens.
    logger.info("Incoming request: %s %s", request.method, request.url.path)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
    )
    if settings.is_production:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response

# --- STRICT CORS ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(
    RequestSizeLimitMiddleware,
    max_bytes=settings.max_request_bytes,
)
app.add_middleware(RequestIDMiddleware)

# Custom StaticFiles
class CORSStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "*"
        return response

storage_service.ensure_dirs()
# Profile photos are intentionally public. Blogs and generated images are served
# through authenticated/share-aware API endpoints, never through this mount.
app.mount(
    "/static/profiles",
    CORSStaticFiles(directory=str(storage_service.PROFILE_ROOT)),
    name="profiles",
)

# --- STREAM MANAGER ---
class StreamManager:
    def __init__(self):
        self.queues: Dict[str, asyncio.Queue] = {}

    def create(self, job_id: str):
        self.queues[job_id] = asyncio.Queue()

    def _make_serializable(self, obj):
        """Recursively convert Pydantic models or other non-serializable objects to dicts."""
        if hasattr(obj, "model_dump"):
            return obj.model_dump()
        if isinstance(obj, list):
            return [self._make_serializable(item) for item in obj]
        if isinstance(obj, dict):
            return {k: self._make_serializable(v) for k, v in obj.items()}
        return obj

    async def push(self, job_id: str, event: str, data: Any):
        if job_id in self.queues:
            serializable_data = self._make_serializable(data)
            await self.queues[job_id].put({"event": event, "data": serializable_data})

    async def generator(self, job_id: str):
        q = self.queues.get(job_id)
        if not q:
            logger.error(f"Worker {os.getpid()} - No queue found for job {job_id}. This request likely hit the wrong Gunicorn worker.")
            yield f"event: error\ndata: {json.dumps({'message': 'Stream queue not found on this worker'})}\n\n"
            return
            
        logger.info(f"Worker {os.getpid()} - Starting stream for job {job_id}")
        try:
            while True:
                try:
                    # Wait for message with a timeout to send heartbeats
                    msg = await asyncio.wait_for(q.get(), timeout=15.0)
                    
                    if msg["event"] == "end":
                        yield f"event: end\ndata: {json.dumps(msg['data'])}\n\n"
                        break
                        
                    yield f"event: {msg['event']}\ndata: {json.dumps(msg['data'])}\n\n"
                except asyncio.TimeoutError:
                    # Send heartbeat to keep connection alive and bypass proxy buffering
                    yield f"event: ping\ndata: {json.dumps({'time': datetime.utcnow().isoformat()})}\n\n"
                    
        except asyncio.CancelledError:
            logger.info(f"Worker {os.getpid()} - Client disconnected from stream {job_id}")
        finally:
            self.queues.pop(job_id, None)

stream_manager = StreamManager()

# --- Pydantic Models ---

class BlogRequest(BaseModel):
    topic: str = Field(..., description="The subject of the blog to be generated.")
    tone: Optional[str] = Field("Professional", description="The tone/style of the blog.")
    as_of: Optional[str] = Field(None, description="Optional date context for news-based blogs.")

class UpdateBlogRequest(BaseModel):
    content: str = Field(..., description="The updated markdown content.")

class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    blog_title: Optional[str] = None
    download_url: Optional[str] = None
    images: List[str] = Field(default_factory=list)
    plan: Optional[Any] = None
    evidence: Optional[List[Any]] = None
    error: Optional[str] = None
    meta_description: Optional[str] = None
    keywords: Optional[str] = None
    tone: Optional[str] = None
    thoughts: List[str] = Field(default_factory=list)
    intermediate_content: Optional[str] = ""
    is_public: bool = False
    share_url: Optional[str] = None

# --- Background Task ---

def _blog_is_cancelled(job_id: str) -> bool:
    with next(get_session()) as session:
        blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
        return bool(blog and blog.status == "abandoned")


def _cancel_in_process_job(job_id: str) -> None:
    with next(get_session()) as session:
        job = job_service.get_job(session, job_id)
        if job:
            job_service.cancel_job(session, job_id)
            return

        blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
        if blog and blog.status in {"queued", "processing"}:
            blog.status = "abandoned"
            db_user = session.get(User, blog.user_id)
            if db_user:
                db_user.credits_left += 1
                session.add(db_user)
            session.add(blog)
            session.commit()


def _fail_in_process_job(job_id: str, error: str) -> None:
    with next(get_session()) as session:
        blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
        if blog and blog.status not in {"abandoned", "completed"}:
            blog.status = "failed"
            blog.error = error
            session.add(blog)
            session.commit()


async def generate_blog_task_streaming(
    job_id: str,
    topic: str,
    tone: str,
    user_id: int,
):
    """Legacy in-process path used when USE_DURABLE_JOBS is false."""
    async with generation_semaphore:
        logger.info(f"Worker {os.getpid()} - Streaming task started for Job ID: {job_id}")

        with next(get_session()) as session:
            db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
            if db_blog:
                db_blog.status = "processing"
                db_blog.thoughts_json = "[]"
                db_blog.intermediate_content = ""
                session.add(db_blog)
                session.commit()

        try:
            output = await generation_service.execute_generation(
                job_id,
                topic,
                tone,
                user_id,
                publish=lambda event, data: stream_manager.push(job_id, event, data),
                should_cancel=lambda: _blog_is_cancelled(job_id),
            )
            with next(get_session()) as session:
                blog = generation_service.finalize_blog_result(session, job_id, output)
            if blog and blog.status == "completed":
                await stream_manager.push(job_id, "end", {"status": "completed"})
            else:
                await stream_manager.push(job_id, "end", {"status": "failed"})
        except GenerationCancelled:
            logger.warning(f"Worker {os.getpid()} - Job {job_id} was CANCELLED mid-execution.")
            _cancel_in_process_job(job_id)
            await stream_manager.push(job_id, "end", {"status": "cancelled"})
        except asyncio.CancelledError:
            logger.warning(f"Worker {os.getpid()} - Job {job_id} was CANCELLED mid-execution.")
            _cancel_in_process_job(job_id)
            await stream_manager.push(job_id, "end", {"status": "cancelled"})
        except Exception as e:
            logger.error(f"Error in streaming job {job_id}: {str(e)}", exc_info=True)
            _fail_in_process_job(job_id, str(e))
            await stream_manager.push(job_id, "error", str(e))
            await stream_manager.push(job_id, "end", {"status": "failed"})
        finally:
            running_tasks.pop(job_id, None)


# --- API Router Setup ---

app.include_router(health_router)


@app.on_event("startup")
async def on_startup():
    logger.info("Starting AuthoGraph in %s mode", settings.environment)

    # SQLite is the local-development path. Postgres schema changes go through
    # Alembic, and multiple Gunicorn workers must not race on CREATE TABLE.
    if settings.database_url.startswith("sqlite"):
        create_db_and_tables()
        try:
            run_migrations()
        except Exception as e:
            logger.error(f"Schema migration failed during startup: {e}")


@app.on_event("shutdown")
async def on_shutdown():
    await queue_service.close_pool()


api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(payment.router)
api_router.include_router(support.router)
api_router.include_router(admin.router)
api_router.include_router(publish.router)

@api_router.get("/stream/{job_id}")
async def stream_job_events(
    job_id: str,
    token: str,
    session: Session = Depends(get_session),
):
    """
    SSE Endpoint for real-time updates.
    EventSource cannot send headers, so it uses a short-lived signed token.
    """
    claims = decode_stream_token(token)
    if not claims or claims.get("job_id") != job_id:
        raise HTTPException(status_code=401, detail="Invalid stream token.")
    db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
    if not db_blog or str(db_blog.user_id) != str(claims.get("sub")):
        raise HTTPException(status_code=404, detail="Job not found.")

    return StreamingResponse(
        stream_manager.generator(job_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # Critical for Nginx
        }
    )

@api_router.post("/cancel/{job_id}")
async def cancel_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    """Cancel a queued/running job and refund its credit exactly once."""
    db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
    if not db_blog or db_blog.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Job not found")

    job = job_service.get_job(session, job_id)
    if job:
        job_service.cancel_job(session, job_id, "Cancelled by user.")
        logger.warning("Cancellation requested for durable job %s", job_id)
    elif db_blog.status in {"queued", "processing"}:
        # Legacy in-process job without a durable Job row.
        db_blog.status = "abandoned"
        db_user = session.get(User, current_user.id)
        if db_user:
            db_user.credits_left += 1
            session.add(db_user)
        session.add(db_blog)
        session.commit()
        logger.warning("Cancellation requested for in-process job %s", job_id)

    # Immediate local cancellation when the legacy task runs in this process.
    if job_id in running_tasks:
        running_tasks[job_id].cancel()
        return {
            "status": "cancelled",
            "message": "Task termination signal sent locally and status marked globally.",
        }

    return {
        "status": "cancelled",
        "message": "Job marked as cancelled. The worker will stop at the next safe point.",
    }

@api_router.post("/jobs", response_model=Dict[str, str], status_code=202)
@api_router.post("/generate", response_model=Dict[str, str], status_code=202)
@limiter.limit("5/minute")
async def create_blog_job(
    request: Request,
    blog_req: BlogRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    if idempotency_key and len(idempotency_key) > 200:
        raise HTTPException(status_code=400, detail="Idempotency-Key is too long.")

    logger.info(
        "--- API REQUEST --- User ID: %s | Topic: %s | Tone: %s",
        current_user.id,
        blog_req.topic,
        blog_req.tone,
    )

    if settings.use_durable_jobs:
        try:
            job, created = job_service.create_job(
                session,
                user=current_user,
                topic=blog_req.topic,
                tone=blog_req.tone,
                idempotency_key=idempotency_key,
            )
        except job_service.InsufficientCredits as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        if created or job.status == "queued":
            try:
                await queue_service.enqueue_generation_job(job.job_id, job.attempts)
            except queue_service.QueueUnavailable as exc:
                logger.error("Durable job %s could not be enqueued: %s", job.job_id, exc)
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "The job was accepted but the worker queue is unavailable. "
                        "Retry with the same Idempotency-Key."
                    ),
                ) from exc

        return {
            "job_id": job.job_id,
            "stream_token": create_stream_token(job.job_id, current_user.id or 0),
            "status": job.status,
        }

    if current_user.credits_left <= 0:
        raise HTTPException(status_code=403, detail="Free tier limit reached. Please upgrade.")

    job_id = str(uuid.uuid4())

    # The in-process path keeps its local SSE queue until the durable event log
    # lands in Week 7. Durable jobs fall back to polling in the frontend.
    stream_manager.create(job_id)

    new_blog = Blog(
        job_id=job_id, 
        user_id=current_user.id, 
        topic=blog_req.topic, 
        tone=blog_req.tone,
        status="queued"
    )
    session.add(new_blog)
    
    db_user = session.get(User, current_user.id)
    if not db_user: raise HTTPException(status_code=404, detail="User not found")
    db_user.credits_left -= 1
    session.add(db_user)
    session.commit()
    
    # Use asyncio.create_task instead of background_tasks to allow tracking/cancellation
    task = asyncio.create_task(
        generate_blog_task_streaming(
            job_id,
            blog_req.topic,
            blog_req.tone,
            current_user.id or 0,
        )
    )
    running_tasks[job_id] = task

    return {
        "job_id": job_id,
        "stream_token": create_stream_token(job_id, current_user.id or 0),
        "status": "queued",
    }

# --- Standard Endpoints (Status, History, Public) ---
@api_router.get("/status/{job_id}")
async def get_job_status(
    db_blog: Blog = Depends(get_owned_blog),
    session: Session = Depends(get_session),
):
    job = job_service.get_job(session, db_blog.job_id)
    return {
        "job_id": db_blog.job_id,
        "status": db_blog.status,
        "job_status": job.status if job else db_blog.status,
        "attempts": job.attempts if job else 0,
        "max_attempts": job.max_attempts if job else 0,
        "next_retry_at": (
            job.next_retry_at.isoformat() if job and job.next_retry_at else None
        ),
        "blog_title": db_blog.title or db_blog.topic,
        "download_url": db_blog.download_url,
        "images": json.loads(db_blog.images_json) if db_blog.images_json else [],
        "plan": json.loads(db_blog.plan_json) if db_blog.plan_json else None,
        "evidence": json.loads(db_blog.evidence_json) if db_blog.evidence_json else [],
        "error": db_blog.error or (job.error if job else None),
        "meta_description": db_blog.meta_description,
        "keywords": db_blog.keywords,
        "tone": db_blog.tone,
        "thoughts": json.loads(db_blog.thoughts_json) if db_blog.thoughts_json else [],
        "intermediate_content": db_blog.intermediate_content or "",
        "is_public": db_blog.is_public,
        "share_url": settings.share_url(db_blog.job_id) if db_blog.is_public else None,
    }

@api_router.patch("/blogs/{job_id}")
async def update_blog_content(
    update_req: UpdateBlogRequest,
    db_blog: Blog = Depends(get_owned_blog),
):
    try:
        storage_service.write_blog(
            db_blog.user_id,
            db_blog.job_id,
            update_req.content,
        )
        return {"status": "success", "message": "Blog updated successfully"}
    except Exception as e:
        logger.error(f"Failed to save blog edit: {e}")
        raise HTTPException(
            status_code=500, detail="Failed to save changes to file"
        ) from e

@api_router.get("/blogs/{job_id}/content")
async def get_blog_content(db_blog: Blog = Depends(get_owned_blog)):
    content = storage_service.read_blog(db_blog.user_id, db_blog.job_id)
    if content is None:
        raise HTTPException(status_code=404, detail="Blog content not found.")
    return Response(content=content, media_type="text/markdown; charset=utf-8")


@api_router.post("/blogs/{job_id}/share")
async def share_blog(
    db_blog: Blog = Depends(get_owned_blog),
    session: Session = Depends(get_session),
):
    if db_blog.status != "completed":
        raise HTTPException(status_code=400, detail="Only completed blogs can be shared.")
    db_blog.is_public = True
    db_blog.shared_at = datetime.utcnow()
    session.add(db_blog)
    session.commit()
    return {"is_public": True, "share_url": settings.share_url(db_blog.job_id)}


@api_router.delete("/blogs/{job_id}/share")
async def unshare_blog(
    db_blog: Blog = Depends(get_owned_blog),
    session: Session = Depends(get_session),
):
    db_blog.is_public = False
    db_blog.shared_at = None
    session.add(db_blog)
    session.commit()
    return {"is_public": False}


@api_router.get("/assets/{job_id}/{filename}")
async def get_blog_asset(
    job_id: str,
    filename: str,
    current_user: User | None = Depends(get_current_user_optional),
    session: Session = Depends(get_session),
):
    db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
    if not db_blog:
        raise HTTPException(status_code=404, detail="Asset not found.")
    if not db_blog.is_public and (
        not current_user
        or (db_blog.user_id != current_user.id and not current_user.is_admin)
    ):
        raise HTTPException(status_code=404, detail="Asset not found.")

    try:
        path = storage_service.image_path(db_blog.user_id, db_blog.job_id, filename)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Asset not found.") from exc
    if not path.exists():
        raise HTTPException(status_code=404, detail="Asset not found.")

    return FileResponse(
        path,
        media_type=storage_service.image_content_type(filename),
        headers={
            "Cache-Control": (
                "public, max-age=86400"
                if db_blog.is_public
                else "private, max-age=3600"
            ),
            "Access-Control-Allow-Origin": "*",
        },
    )


@api_router.get("/public/blogs/{job_id}")
async def get_public_blog(job_id: str, session: Session = Depends(get_session)):
    db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
    if (
        not db_blog
        or db_blog.status != "completed"
        or not db_blog.is_public
    ):
        raise HTTPException(status_code=404, detail="Blog not found or not shared.")
    content = storage_service.read_blog(db_blog.user_id, db_blog.job_id)
    if content is None:
        raise HTTPException(status_code=404, detail="Blog content not found.")
    return {
        "title": db_blog.title,
        "content": content,
        "meta_description": db_blog.meta_description,
        "author": "AuthoGraph User",
    }

@api_router.get("/history", response_model=List[JobStatusResponse])
async def get_history(current_user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    statement = select(Blog).where(Blog.user_id == current_user.id).order_by(Blog.created_at.desc())
    blogs = session.exec(statement).all()
    return [
        {
            "job_id": b.job_id,
            "status": b.status,
            "blog_title": b.title or b.topic,
            "download_url": b.download_url,
            "images": json.loads(b.images_json) if b.images_json else [],
            "plan": json.loads(b.plan_json) if b.plan_json else None,
            "evidence": json.loads(b.evidence_json) if b.evidence_json else [],
            "error": b.error,
            "is_public": b.is_public,
            "share_url": settings.share_url(b.job_id) if b.is_public else None,
        } for b in blogs
    ]

# Public render endpoint for Medium
@api_router.get("/public/render/{job_id}", response_class=HTMLResponse)
async def render_public_blog(job_id: str, session: Session = Depends(get_session)):
    db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
    if (
        not db_blog
        or db_blog.status != "completed"
        or not db_blog.is_public
    ):
        raise HTTPException(status_code=404, detail="Blog not found or not shared.")
    content = storage_service.read_blog(db_blog.user_id, db_blog.job_id)
    if content is None:
        raise HTTPException(status_code=404, detail="Blog content not found.")

    html_body = markdown.markdown(content, extensions=["extra", "codehilite", "toc"])
    html_body = sanitize_html(html_body)
    api_base_url = settings.public_api_url.rstrip("/")
    html_body = html_body.replace(
        'src="/api/v1/assets/',
        f'src="{api_base_url}/api/v1/assets/',
    )
    title = html.escape(db_blog.title or "AuthoGraph AI Blog")
    description = html.escape((db_blog.meta_description or "")[:160])
    canonical_url = html.escape(settings.share_url(job_id), quote=True)
    csp = (
        "default-src 'none'; img-src 'self' https: data:; "
        "style-src 'unsafe-inline'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'none'"
    )
    body = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{title}</title><meta name="description" content="{description}"><link rel="canonical" href="{canonical_url}"><meta name="author" content="AuthoGraph AI"><style>body {{ font-family: Georgia, serif; line-height: 1.8; max-width: 740px; margin: 50px auto; padding: 20px; color: #292929; }} h1 {{ font-family: sans-serif; font-size: 42px; }} img {{ max-width: 100%; height: auto; display: block; margin: 2em auto; }} pre {{ background: #f4f4f4; padding: 20px; overflow-x: auto; }}</style></head><body><article><header><h1>{title}</h1></header><section class="content">{html_body}</section></article></body></html>"""
    return HTMLResponse(
        content=body,
        headers={"Content-Security-Policy": csp},
    )

app.include_router(api_router)
