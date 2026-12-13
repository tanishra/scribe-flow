import asyncio
import html
import json
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import markdown
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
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
from .main import stream_run
from .middleware import RequestIDMiddleware, RequestSizeLimitMiddleware
from .migrate import run_migrations
from .rate_limit import limiter
from .routers import admin, auth, payment, publish, support
from .schemas.db_models import Blog, User
from .services import storage_service
from .services.auth_service import create_stream_token, decode_stream_token
from .services.content_safety import sanitize_html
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

async def generate_blog_task_streaming(
    job_id: str,
    topic: str,
    tone: str,
    user_id: int,
):
    """Background worker that pushes updates to the StreamManager and persists progress to DB."""
    async with generation_semaphore:
        logger.info(f"Worker {os.getpid()} - Streaming task started for Job ID: {job_id}")
        
        # 1. Update DB to Processing
        with next(get_session()) as session:
            db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
            if db_blog:
                db_blog.status = "processing"
                db_blog.thoughts_json = "[]"
                db_blog.intermediate_content = ""
                session.add(db_blog)
                session.commit()

        try:
            final_output = {}
            current_thoughts = []
            current_md = ""
            
            # 2. Run the Streaming Workflow
            async for event_type, event_data in stream_run(
                topic, tone=tone, user_id=user_id, job_id=job_id
            ):
                # CHECK FOR CANCELLATION (Database-driven for multi-worker support)
                if event_type == "thought": # Check on every log/thought event
                    # Persist thoughts to DB for polling fallback
                    current_thoughts.append(event_data)
                    with next(get_session()) as session:
                        db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
                        if db_blog:
                            if db_blog.status == "abandoned":
                                logger.warning(f"Worker {os.getpid()} - Detected ABANDONED status for {job_id}. Terminating.")
                                return
                            db_blog.thoughts_json = json.dumps(current_thoughts)
                            session.add(db_blog)
                            session.commit()

                # Push to SSE stream
                await stream_manager.push(job_id, event_type, event_data)
                
                # Accumulate state data as it arrives
                if event_type in ["plan", "evidence", "image_specs", "seo"]:
                    final_output[event_type] = event_data
                elif event_type == "content":
                    current_md = event_data
                    with next(get_session()) as session:
                        db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
                        if db_blog:
                            db_blog.intermediate_content = current_md
                            session.add(db_blog)
                            session.commit()
                elif event_type == "complete":
                    final_output.update(event_data)
                    # Once complete is yielded, we can stop the loop
                    break

            # 3. Process Result (Persistence)
            if final_output.get("plan") or final_output.get("final"):
                plan = final_output.get("plan")
                evidence = final_output.get("evidence", [])
                image_specs = final_output.get("image_specs", [])
                seo_data = final_output.get("seo", {})
                
                raw_title = "Unknown Title"
                if plan:
                    raw_title = plan.blog_title if hasattr(plan, "blog_title") else plan.get("blog_title", "Unknown Title")
                
                download_url = f"/api/v1/blogs/{job_id}/content"
                image_urls = [
                    storage_service.asset_url(job_id, spec["filename"])
                    for spec in image_specs
                ]

                # Serialization logic
                plan_dict = plan.model_dump() if hasattr(plan, "model_dump") else plan
                evidence_list = []
                for e in evidence:
                    if hasattr(e, "model_dump"): evidence_list.append(e.model_dump())
                    elif isinstance(e, dict): evidence_list.append(e)
                    else: evidence_list.append(str(e))

                with next(get_session()) as session:
                    db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
                    if db_blog:
                        # Final check: Don't mark as completed if it was abandoned while we were processing the results
                        if db_blog.status == "abandoned":
                            logger.warning(f"Job {job_id} was abandoned at the very end. Skipping completion.")
                            return

                        db_blog.status = "completed"
                        db_blog.title = raw_title
                        db_blog.download_url = download_url
                        db_blog.plan_json = json.dumps(plan_dict) if plan_dict else db_blog.plan_json
                        db_blog.evidence_json = json.dumps(evidence_list) if evidence_list else db_blog.evidence_json
                        db_blog.images_json = json.dumps(image_urls) if image_urls else db_blog.images_json
                        db_blog.meta_description = seo_data.get("meta_description") if seo_data else db_blog.meta_description
                        db_blog.keywords = seo_data.get("keywords") if seo_data else db_blog.keywords
                        db_blog.thoughts_json = json.dumps(current_thoughts)
                        db_blog.updated_at = datetime.utcnow()
                        session.add(db_blog)
                        session.commit()
                
                await stream_manager.push(job_id, "end", {"status": "completed"})
            else:
                with next(get_session()) as session:
                    db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
                    if db_blog and db_blog.status == "completed":
                        await stream_manager.push(job_id, "end", {"status": "completed"})
                        return
                raise Exception("Workflow finished but returned no output.")
        except asyncio.CancelledError:
            logger.warning(f"Worker {os.getpid()} - Job {job_id} was CANCELLED mid-execution. Refunding credit.")
            with next(get_session()) as session:
                db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
                if db_blog:
                    db_user = session.get(User, db_blog.user_id)
                    db_blog.status = "abandoned"
                    if db_user:
                        db_user.credits_left += 1 # REFUND
                        session.add(db_user)
                    session.add(db_blog)
                    session.commit()
            await stream_manager.push(job_id, "end", {"status": "cancelled"})
        except Exception as e:
            logger.error(f"Error in streaming job {job_id}: {str(e)}", exc_info=True)
            with next(get_session()) as session:
                db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
                if db_blog:
                    db_blog.status = "failed"
                    db_blog.error = str(e)
                    session.add(db_blog)
                    session.commit()
            await stream_manager.push(job_id, "error", str(e))
            await stream_manager.push(job_id, "end", {"status": "failed"})
        finally:
            running_tasks.pop(job_id, None)

# --- API Router Setup ---

app.include_router(health_router)


@app.on_event("startup")
def on_startup():
    logger.info("Starting AuthoGraph in %s mode", settings.environment)

    # Local development convenience. Production schema changes go through Alembic.
    create_db_and_tables()

    # Run lightweight schema migrations to add missing columns like 'thoughts_json'
    try:
        run_migrations()
    except Exception as e:
        logger.error(f"Schema migration failed during startup: {e}")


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
    """Aborts a running asyncio task and triggers the refund. Updates DB status to allow multi-worker cancellation."""
    db_blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
    if not db_blog or db_blog.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Job not found")

    # 1. Update Database IMMEDIATELY (This is the Global Stop Signal)
    if db_blog.status in ["queued", "processing"]:
        db_blog.status = "abandoned"
        db_user = session.get(User, current_user.id)
        if db_user:
            db_user.credits_left += 1 # Refund
            session.add(db_user)
        session.add(db_blog)
        session.commit()
        logger.warning(f"Global cancellation signal (abandoned status) set for job {job_id}")

    # 2. Local Task Cancellation (Immediate if on the same worker)
    if job_id in running_tasks:
        running_tasks[job_id].cancel()
        return {"status": "cancelled", "message": "Task termination signal sent locally and status marked globally."}
    
    return {"status": "cancelled", "message": "Job marked as abandoned globally. Background worker will stop shortly."}

@api_router.post("/generate", response_model=Dict[str, str], status_code=202)
@limiter.limit("5/minute")
async def create_blog_job(
    request: Request,
    blog_req: BlogRequest,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    if current_user.credits_left <= 0:
        raise HTTPException(status_code=403, detail="Free tier limit reached. Please upgrade.")

    job_id = str(uuid.uuid4())
    logger.info(f"--- API REQUEST --- User ID: {current_user.id} | Topic: {blog_req.topic} | Tone: {blog_req.tone}")
    
    # Create the Queue for this job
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
    }

# --- Standard Endpoints (Status, History, Public) ---
@api_router.get("/status/{job_id}")
async def get_job_status(db_blog: Blog = Depends(get_owned_blog)):
    return {
        "job_id": db_blog.job_id,
        "status": db_blog.status,
        "blog_title": db_blog.title or db_blog.topic,
        "download_url": db_blog.download_url,
        "images": json.loads(db_blog.images_json) if db_blog.images_json else [],
        "plan": json.loads(db_blog.plan_json) if db_blog.plan_json else None,
        "evidence": json.loads(db_blog.evidence_json) if db_blog.evidence_json else [],
        "error": db_blog.error,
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
