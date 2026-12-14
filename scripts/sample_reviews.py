"""Create a weekly human-review sample from recent completed blogs."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import get_session
from app.repositories.blogs import BlogRepository
from app.settings import get_settings
from app.utils.time import utcnow

settings = get_settings()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--out", default="docs/review-sample.md")
    args = parser.parse_args()

    since = utcnow() - timedelta(days=args.days)
    with next(get_session()) as session:
        blogs = BlogRepository(session).list_recent_completed(
            limit=args.limit,
            since=since,
        )

    lines = [
        "# Weekly human review sample",
        "",
        f"Window: last {args.days} day(s). Cases: {len(blogs)}.",
        "",
    ]
    for blog in blogs:
        quality = {}
        if blog.quality_json:
            try:
                quality = json.loads(blog.quality_json)
            except (TypeError, ValueError):
                quality = {}
        citation = quality.get("citation", {})
        lines.extend(
            [
                f"## {blog.title or blog.topic}",
                "",
                f"- job_id: `{blog.job_id}`",
                f"- slug: `{blog.slug or ''}`",
                f"- citation coverage: {citation.get('coverage', 'n/a')}",
                f"- duplication: {quality.get('duplication', 'n/a')}",
                f"- originality: {quality.get('originality', 'n/a')}",
                f"- reading ease: {quality.get('reading_ease', 'n/a')}",
                f"- unsupported claims: {citation.get('unsupported', [])}",
                f"- share: {settings.share_url(blog.job_id)}",
                "",
            ]
        )
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {args.out} with {len(blogs)} case(s).")


if __name__ == "__main__":
    main()
