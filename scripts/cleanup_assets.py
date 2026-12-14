"""Delete orphaned assets and assets for old failed/abandoned drafts.

Usage:
    python scripts/cleanup_assets.py
    python scripts/cleanup_assets.py --apply
    python scripts/cleanup_assets.py --days 60 --apply
"""

from __future__ import annotations

import argparse
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlmodel import select

from app.database import get_session
from app.schemas.db_models import Asset, Blog
from app.services import asset_service, storage_service
from app.settings import get_settings
from app.utils.time import utcnow


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--days", type=int, default=settings.asset_retention_days)
    args = parser.parse_args()

    cutoff = utcnow() - timedelta(days=args.days)
    with next(get_session()) as session:
        candidates = {asset.id: asset for asset in asset_service.orphaned_assets(session)}
        old_drafts = session.exec(
            select(Blog).where(
                Blog.updated_at < cutoff,
                Blog.status.in_(["failed", "abandoned"]),
            )
        ).all()
        for blog in old_drafts:
            for asset in session.exec(
                select(Asset).where(Asset.job_id == blog.job_id)
            ).all():
                candidates[asset.id] = asset

        candidates = list(candidates.values())
        print(f"Found {len(candidates)} asset(s) eligible for cleanup.")
        for asset in candidates:
            print(f"{asset.object_key} (job={asset.job_id}, kind={asset.kind})")
            if args.apply:
                try:
                    storage_service.delete_key(asset.object_key)
                except Exception as exc:
                    print(f"  storage delete failed: {exc}")
                    continue
                asset_service.delete_asset(session, asset, commit=False)
        if args.apply and candidates:
            session.commit()
            print(f"Deleted {len(candidates)} asset(s).")
        elif not args.apply:
            print("Dry run. Re-run with --apply to delete.")


if __name__ == "__main__":
    main()
