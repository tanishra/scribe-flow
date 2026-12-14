"""Core API routers."""

from __future__ import annotations

from fastapi import APIRouter

from ...routers import admin, auth, payment, publishing, support
from . import assets, blogs, jobs

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(payment.router)
api_router.include_router(support.router)
api_router.include_router(admin.router)
api_router.include_router(publishing.router)
api_router.include_router(jobs.router)
api_router.include_router(blogs.router)
api_router.include_router(assets.router)

__all__ = ["api_router"]
