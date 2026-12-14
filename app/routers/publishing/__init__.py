"""One module per publishing platform."""

from __future__ import annotations

from fastapi import APIRouter

from . import devto, hashnode, linkedin, medium

router = APIRouter(prefix="/publish", tags=["Publishing"])
router.include_router(linkedin.router)
router.include_router(devto.router)
router.include_router(hashnode.router)
router.include_router(medium.router)

__all__ = ["router"]
