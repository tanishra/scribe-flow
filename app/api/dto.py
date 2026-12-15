"""HTTP request/response DTOs for core API routes."""

from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, Field


class BlogRequest(BaseModel):
    topic: str = Field(..., description="The subject of the blog to be generated.")
    tone: Optional[str] = Field(
        "Professional",
        description="The tone/style of the blog.",
    )
    as_of: Optional[str] = Field(
        None,
        description="Optional date context for news-based blogs.",
    )


class UpdateBlogRequest(BaseModel):
    content: str = Field(..., description="The updated markdown content.")


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    created_at: Optional[datetime] = None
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
    slug: Optional[str] = None
    quality: Optional[Any] = None


class JobCreatedResponse(BaseModel):
    job_id: str
    stream_token: str
    status: str


class JobCancelledResponse(BaseModel):
    status: str
    message: str


class ShareResponse(BaseModel):
    is_public: bool
    share_url: Optional[str] = None
