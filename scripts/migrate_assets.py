"""Move legacy title-based assets into owner/job-scoped storage.

Usage:
    python scripts/migrate_assets.py           # dry run
    python scripts/migrate_assets.py --apply   # copy files and update rows
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlmodel import select

from app.database import get_session
from app.schemas.db_models import Blog
from app.services import storage_service

LEGACY_BLOG_ROOT = Path("outputs/blogs")
LEGACY_IMAGE_ROOT = Path("outputs/images")


def _legacy_filename(url: str, prefix: str) -> str | None:
    marker = f"/static/{prefix}/"
    if marker not in url:
        return None
    return Path(url.split(marker, 1)[1].split("?", 1)[0]).name


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    storage_service.ensure_dirs()
    moved_blogs = 0
    moved_images = 0

    with next(get_session()) as session:
        blogs = session.exec(select(Blog)).all()
        for blog in blogs:
            changed = False

            old_filename = _legacy_filename(blog.download_url or "", "blogs")
            if old_filename:
                source = LEGACY_BLOG_ROOT / old_filename
                target = storage_service.blog_path(blog.user_id, blog.job_id)
                if source.exists() and not target.exists():
                    print(f"blog: {source} -> {target}")
                    if args.apply:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(source, target)
                        moved_blogs += 1
                blog.download_url = f"/api/v1/blogs/{blog.job_id}/content"
                changed = True
            elif blog.download_url and blog.download_url.startswith("/static/"):
                blog.download_url = f"/api/v1/blogs/{blog.job_id}/content"
                changed = True

            try:
                images = json.loads(blog.images_json or "[]")
            except json.JSONDecodeError:
                images = []
            new_images = []
            for url in images:
                filename = _legacy_filename(str(url), "images")
                if not filename:
                    new_images.append(url)
                    continue
                source = LEGACY_IMAGE_ROOT / filename
                target = storage_service.image_path(blog.user_id, blog.job_id, filename)
                if source.exists() and not target.exists():
                    print(f"image: {source} -> {target}")
                    if args.apply:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(source, target)
                        moved_images += 1
                new_images.append(storage_service.asset_url(blog.job_id, filename))
                changed = True

            if changed:
                blog.images_json = json.dumps(new_images)
                if args.apply:
                    session.add(blog)

        if args.apply:
            session.commit()
            print(
                f"Applied: {moved_blogs} blog(s), {moved_images} image(s) copied."
            )
        else:
            print("Dry run. Re-run with --apply to migrate.")


if __name__ == "__main__":
    main()
