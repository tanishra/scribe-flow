"""Asset metadata persisted independently of the storage backend."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlmodel import Session, select

from ..ports.storage import StoredObject
from ..schemas.db_models import Asset, Blog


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
    asset = session.exec(
        select(Asset).where(Asset.object_key == stored.key)
    ).first()
    if asset:
        asset.user_id = user_id
        asset.job_id = job_id
        asset.kind = kind
        asset.filename = filename
        asset.content_type = stored.content_type
        asset.size = stored.size
        asset.checksum = stored.checksum
        # Share visibility is controlled by the share/unshare endpoints.
        asset.updated_at = datetime.utcnow()
    else:
        asset = Asset(
            user_id=user_id,
            job_id=job_id,
            kind=kind,
            filename=filename,
            object_key=stored.key,
            content_type=stored.content_type,
            size=stored.size,
            checksum=stored.checksum,
            visibility=visibility,
        )
    session.add(asset)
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
    statement = select(Asset).where(
        Asset.job_id == job_id,
        Asset.filename == filename,
    )
    if kind:
        statement = statement.where(Asset.kind == kind)
    return session.exec(statement).first()


def list_assets(
    session: Session,
    *,
    job_id: Optional[str] = None,
    user_id: Optional[int] = None,
    limit: int = 500,
) -> list[Asset]:
    statement = select(Asset).order_by(Asset.created_at.desc()).limit(limit)
    if job_id:
        statement = statement.where(Asset.job_id == job_id)
    if user_id:
        statement = statement.where(Asset.user_id == user_id)
    return list(session.exec(statement).all())


def set_visibility_for_job(
    session: Session,
    job_id: str,
    visibility: str,
    *,
    commit: bool = True,
) -> int:
    assets = session.exec(select(Asset).where(Asset.job_id == job_id)).all()
    now = datetime.utcnow()
    for asset in assets:
        asset.visibility = visibility
        asset.updated_at = now
        session.add(asset)
    if commit:
        session.commit()
    return len(assets)


def delete_asset(session: Session, asset: Asset, *, commit: bool = True) -> None:
    session.delete(asset)
    if commit:
        session.commit()


def orphaned_assets(session: Session) -> list[Asset]:
    """Assets whose blog row no longer exists."""
    job_ids = set(session.exec(select(Blog.job_id)).all())
    return [
        asset
        for asset in session.exec(select(Asset)).all()
        if asset.job_id not in job_ids
    ]
