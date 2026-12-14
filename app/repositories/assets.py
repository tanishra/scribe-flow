"""Asset metadata repository."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlmodel import select

from ..ports.storage import StoredObject
from ..schemas.db_models import Asset
from .base import Repository


class AssetRepository(Repository):
    def get_by_key(self, object_key: str) -> Asset | None:
        return self.session.exec(
            select(Asset).where(Asset.object_key == object_key)
        ).first()

    def get(
        self,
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
        return self.session.exec(statement).first()

    def list(
        self,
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
        return list(self.session.exec(statement).all())

    def list_for_job(self, job_id: str) -> list[Asset]:
        return list(
            self.session.exec(
                select(Asset).where(Asset.job_id == job_id)
            ).all()
        )

    def list_all(self) -> list[Asset]:
        return list(self.session.exec(select(Asset)).all())

    def upsert(
        self,
        *,
        user_id: int,
        job_id: str,
        kind: str,
        filename: str,
        stored: StoredObject,
        visibility: str = "private",
    ) -> Asset:
        asset = self.get_by_key(stored.key)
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
        self.session.add(asset)
        return asset

    def set_visibility(self, job_id: str, visibility: str) -> int:
        assets = self.list_for_job(job_id)
        now = datetime.utcnow()
        for asset in assets:
            asset.visibility = visibility
            asset.updated_at = now
            self.session.add(asset)
        return len(assets)

    def delete(self, asset: Asset) -> None:
        self.session.delete(asset)

    def list_orphaned(self, live_job_ids: set[str]) -> list[Asset]:
        return [
            asset
            for asset in self.list_all()
            if asset.job_id not in live_job_ids
        ]
