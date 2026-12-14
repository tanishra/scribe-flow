"""Liveness and readiness endpoints.

``/healthz`` answers whether the process is alive. ``/readyz`` checks the
database, queue/Redis, storage, and migration revision so load balancers and
orchestrators can stop sending traffic to an instance that cannot serve.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlmodel import Session

from .container import get_container
from .database import get_session
from .services import storage_service
from .settings import get_settings

router = APIRouter(tags=["Health"])
settings = get_settings()


def _migration_revision(session: Session) -> str:
    try:
        value = session.connection().execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
        return str(value)
    except Exception:
        return "unknown"


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "version": settings.app_version}


@router.get("/readyz")
async def readyz(session: Session = Depends(get_session)) -> JSONResponse:
    checks: dict[str, str] = {}
    ready = True

    try:
        session.connection().execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
        ready = False

    checks["migration"] = _migration_revision(session)

    if settings.use_durable_jobs:
        try:
            if not settings.redis_url or not await get_container().queue.ready():
                raise RuntimeError("queue unavailable")
            checks["queue"] = "ok"
        except Exception:
            checks["queue"] = "error"
            ready = False

    if storage_service.ready():
        checks["storage"] = "ok"
    else:
        checks["storage"] = "error"
        ready = False

    body = {
        "status": "ready" if ready else "not_ready",
        "checks": checks,
    }
    return JSONResponse(status_code=200 if ready else 503, content=body)
