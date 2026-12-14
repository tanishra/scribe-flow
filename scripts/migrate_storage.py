"""Move legacy local outputs into the configured storage backend.

Usage:
    python scripts/migrate_storage.py           # dry run
    python scripts/migrate_storage.py --apply   # upload and record assets
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import storage_service


def _blog_files() -> list[tuple[int, str, Path]]:
    files: list[tuple[int, str, Path]] = []
    if not storage_service.BLOG_ROOT.exists():
        return files
    for path in sorted(storage_service.BLOG_ROOT.glob("*/*/blog.md")):
        files.append((int(path.parent.parent.name), path.parent.name, path))
    return files


def _image_files() -> list[tuple[int, str, str, Path]]:
    files: list[tuple[int, str, str, Path]] = []
    if not storage_service.IMAGE_ROOT.exists():
        return files
    for path in sorted(storage_service.IMAGE_ROOT.glob("*/*/*")):
        if path.is_file():
            files.append(
                (
                    int(path.parent.parent.name),
                    path.parent.name,
                    path.name,
                    path,
                )
            )
    return files


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    blogs = _blog_files()
    images = _image_files()
    print(
        f"Found {len(blogs)} blog(s) and {len(images)} image(s) in local outputs."
    )

    copied_blogs = 0
    copied_images = 0
    skipped = 0
    for user_id, job_id, path in blogs:
        print(f"blog: {path} -> {storage_service.blog_key(user_id, job_id)}")
        if args.apply:
            storage_service.write_blog(
                user_id,
                job_id,
                path.read_text(encoding="utf-8"),
            )
            copied_blogs += 1

    for user_id, job_id, filename, path in images:
        try:
            storage_service.image_content_type(filename)
        except ValueError:
            print(f"skip unsupported image: {path}")
            skipped += 1
            continue
        print(
            f"image: {path} -> "
            f"{storage_service.image_key(user_id, job_id, filename)}"
        )
        if args.apply:
            storage_service.write_image_bytes(
                user_id,
                job_id,
                filename,
                path.read_bytes(),
            )
            copied_images += 1

    if args.apply:
        print(
            f"Applied: {copied_blogs} blog(s), {copied_images} image(s); "
            f"skipped {skipped}."
        )
    else:
        print("Dry run. Re-run with --apply to upload and record assets.")


if __name__ == "__main__":
    main()
