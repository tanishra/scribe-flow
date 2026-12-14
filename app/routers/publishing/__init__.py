"""One module per publishing platform."""

from __future__ import annotations

from fastapi import APIRouter

from . import devto, hashnode, linkedin, medium, status

router = APIRouter(prefix="/publish", tags=["Publishing"])
router.include_router(linkedin.router)
router.include_router(devto.router)
router.include_router(hashnode.router)
router.include_router(medium.router)
router.include_router(status.router)

__all__ = ["router"]
