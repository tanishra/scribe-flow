"""Liveness and readiness endpoints.

``/healthz`` answers whether the process is alive. ``/readyz`` also checks the
database, so load balancers and orchestrators can stop sending traffic to an
instance that cannot serve requests.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlmodel import Session

from .database import get_session

router = APIRouter(tags=["Health"])


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
def readyz(session: Session = Depends(get_session)) -> dict[str, str]:
    try:
        session.connection().execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - depends on the environment
        raise HTTPException(status_code=503, detail="database not ready") from exc
    return {"status": "ready"}
