"""Blog status, content, sharing, history, and public rendering routes."""

from __future__ import annotations

import html
import json
from dataclasses import asdict
from typing import List

import markdown
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, Response
from sqlmodel import Session

from ...database import get_session
from ...dependencies import get_current_user, get_owned_blog
from ...modules.generation import GetJobStatus, SaveDraft, ShareBlog
from ...repositories.blogs import BlogRepository
from ...schemas.db_models import Blog, User
from ...services import storage_service
from ...services.content_safety import sanitize_html
from ...services.logging_service import logger
from ...settings import get_settings
from ..dto import JobStatusResponse, ShareResponse, UpdateBlogRequest
from ..helpers import get_blog

router = APIRouter()
settings = get_settings()


@router.get("/status/{job_id}")
async def get_job_status(
    db_blog: Blog = Depends(get_owned_blog),
    session: Session = Depends(get_session),
):
    return GetJobStatus(session).execute(db_blog)


@router.patch("/blogs/{job_id}")
async def update_blog_content(
    update_req: UpdateBlogRequest,
    db_blog: Blog = Depends(get_owned_blog),
):
    try:
        SaveDraft().execute(db_blog, update_req.content)
        return {"status": "success", "message": "Blog updated successfully"}
    except Exception as exc:
        logger.error("Failed to save blog edit: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="Failed to save changes to file",
        ) from exc


@router.get("/blogs/{job_id}/content")
async def get_blog_content(db_blog: Blog = Depends(get_owned_blog)):
    content = storage_service.read_blog(db_blog.user_id, db_blog.job_id)
    if content is None:
        raise HTTPException(status_code=404, detail="Blog content not found.")
    return Response(content=content, media_type="text/markdown; charset=utf-8")


@router.post("/blogs/{job_id}/share", response_model=ShareResponse)
async def share_blog(
    db_blog: Blog = Depends(get_owned_blog),
    session: Session = Depends(get_session),
):
    if db_blog.status != "completed":
        raise HTTPException(
            status_code=400,
            detail="Only completed blogs can be shared.",
        )
    return asdict(ShareBlog(session).execute(db_blog, shared=True))


@router.delete("/blogs/{job_id}/share", response_model=ShareResponse)
async def unshare_blog(
    db_blog: Blog = Depends(get_owned_blog),
    session: Session = Depends(get_session),
):
    return asdict(ShareBlog(session).execute(db_blog, shared=False))


@router.get("/public/blogs/{job_id}")
async def get_public_blog(
    job_id: str,
    session: Session = Depends(get_session),
):
    db_blog = get_blog(session, job_id)
    if not db_blog or db_blog.status != "completed" or not db_blog.is_public:
        raise HTTPException(status_code=404, detail="Blog not found or not shared.")
    content = storage_service.read_blog(db_blog.user_id, db_blog.job_id)
    if content is None:
        raise HTTPException(status_code=404, detail="Blog content not found.")
    seo = {}
    if db_blog.seo_json:
        try:
            seo = json.loads(db_blog.seo_json)
        except (TypeError, ValueError):
            seo = {}
    return {
        "title": db_blog.title,
        "content": content,
        "meta_description": db_blog.meta_description,
        "author": "AuthoGraph User",
        "slug": db_blog.slug,
        "schema_markup": seo.get("schema_markup", {}),
    }


@router.get("/history", response_model=List[JobStatusResponse])
async def get_history(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    blogs = BlogRepository(session).list_for_user(current_user.id or 0)
    return [
        {
            "job_id": blog.job_id,
            "status": blog.status,
            "created_at": blog.created_at,
            "blog_title": blog.title or blog.topic,
            "download_url": blog.download_url,
            "images": (
                json.loads(blog.images_json) if blog.images_json else []
            ),
            "plan": json.loads(blog.plan_json) if blog.plan_json else None,
            "evidence": (
                json.loads(blog.evidence_json) if blog.evidence_json else []
            ),
            "error": blog.error,
            "is_public": blog.is_public,
            "share_url": (
                settings.share_url(blog.job_id) if blog.is_public else None
            ),
            "slug": blog.slug,
            "quality": (
                json.loads(blog.quality_json) if blog.quality_json else None
            ),
        }
        for blog in blogs
    ]


@router.get("/public/render/{job_id}", response_class=HTMLResponse)
async def render_public_blog(
    job_id: str,
    session: Session = Depends(get_session),
):
    db_blog = get_blog(session, job_id)
    if not db_blog or db_blog.status != "completed" or not db_blog.is_public:
        raise HTTPException(status_code=404, detail="Blog not found or not shared.")
    content = storage_service.read_blog(db_blog.user_id, db_blog.job_id)
    if content is None:
        raise HTTPException(status_code=404, detail="Blog content not found.")

    html_body = markdown.markdown(
        content,
        extensions=["extra", "codehilite", "toc"],
    )
    html_body = sanitize_html(html_body)
    api_base_url = settings.public_api_url.rstrip("/")
    html_body = html_body.replace(
        'src="/api/v1/assets/',
        f'src="{api_base_url}/api/v1/assets/',
    )
    title = html.escape(db_blog.title or "AuthoGraph AI Blog")
    description = html.escape((db_blog.meta_description or "")[:160])
    canonical_url = html.escape(settings.share_url(job_id), quote=True)
    schema_script = ""
    if db_blog.seo_json:
        try:
            seo = json.loads(db_blog.seo_json)
        except (TypeError, ValueError):
            seo = {}
        schema = seo.get("schema_markup")
        if schema:
            payload = json.dumps(schema).replace("</", "<\\/")
            schema_script = (
                '<script type="application/ld+json">'
                f"{payload}</script>"
            )
    csp = (
        "default-src 'none'; img-src 'self' https: data:; "
        "style-src 'unsafe-inline'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'none'"
    )
    body = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{title}</title><meta name="description" content="{description}"><link rel="canonical" href="{canonical_url}"><meta name="author" content="AuthoGraph AI">{schema_script}<style>body {{ font-family: Georgia, serif; line-height: 1.8; max-width: 740px; margin: 50px auto; padding: 20px; color: #292929; }} h1 {{ font-family: sans-serif; font-size: 42px; }} img {{ max-width: 100%; height: auto; display: block; margin: 2em auto; }} pre {{ background: #f4f4f4; padding: 20px; overflow-x: auto; }}</style></head><body><article><header><h1>{title}</h1></header><section class="content">{html_body}</section></article></body></html>"""
    return HTMLResponse(
        content=body,
        headers={"Content-Security-Policy": csp},
    )
