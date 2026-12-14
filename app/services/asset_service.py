"""Asset metadata application service.

All queries are delegated to ``AssetRepository``; this module keeps the
transaction/commit semantics used by the storage facade and scripts.
"""

from __future__ import annotations

from typing import Optional

from sqlmodel import Session

from ..ports.storage import StoredObject
from ..repositories.assets import AssetRepository
from ..repositories.blogs import BlogRepository
from ..schemas.db_models import Asset


def record_asset(
    session: Session,
    *,
    user_id: int,
    job_id: str,
    kind: str,
    filename: str,
    stored: StoredObject,
    visibility: str = "private",
    commit: bool = True,
) -> Asset:
    asset = AssetRepository(session).upsert(
        user_id=user_id,
        job_id=job_id,
        kind=kind,
        filename=filename,
        stored=stored,
        visibility=visibility,
    )
    if commit:
        session.commit()
        session.refresh(asset)
    return asset


def get_asset(
    session: Session,
    job_id: str,
    filename: str,
    *,
    kind: Optional[str] = None,
) -> Asset | None:
    return AssetRepository(session).get(job_id, filename, kind=kind)


def list_assets(
    session: Session,
    *,
    job_id: Optional[str] = None,
    user_id: Optional[int] = None,
    limit: int = 500,
) -> list[Asset]:
    return AssetRepository(session).list(
        job_id=job_id,
        user_id=user_id,
        limit=limit,
    )


def set_visibility_for_job(
    session: Session,
    job_id: str,
    visibility: str,
    *,
    commit: bool = True,
) -> int:
    count = AssetRepository(session).set_visibility(job_id, visibility)
    if commit:
        session.commit()
    return count


def delete_asset(session: Session, asset: Asset, *, commit: bool = True) -> None:
    AssetRepository(session).delete(asset)
    if commit:
        session.commit()


def orphaned_assets(session: Session) -> list[Asset]:
    """Assets whose blog row no longer exists."""
    live_job_ids = BlogRepository(session).job_ids()
    return AssetRepository(session).list_orphaned(live_job_ids)
