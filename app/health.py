"""Liveness and readiness endpoints.

``/healthz`` answers whether the process is alive. ``/readyz`` also checks the
database, so load balancers and orchestrators can stop sending traffic to an
instance that cannot serve requests.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlmodel import Session

from .container import get_container
from .database import get_session
from .settings import get_settings

router = APIRouter(tags=["Health"])
settings = get_settings()


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(session: Session = Depends(get_session)) -> dict[str, str]:
    try:
        session.connection().execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - depends on the environment
        raise HTTPException(status_code=503, detail="database not ready") from exc

    if settings.use_durable_jobs:
        if not settings.redis_url or not await get_container().queue.ready():
            raise HTTPException(status_code=503, detail="job queue not ready")
    return {"status": "ready"}
