"""Print a baseline snapshot of the current database.

This is intentionally read-only. Use it before implementation and after major
changes to see whether the system is improving reliability.

Usage:
    python scripts/baseline_metrics.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func
from sqlmodel import select

from app.database import get_session
from app.schemas.db_models import Blog, Feedback, Transaction, User
from app.settings import get_settings


def main() -> None:
    settings = get_settings()
    metrics: dict[str, object] = {"environment": settings.environment}

    try:
        with next(get_session()) as session:
            metrics["users"] = session.exec(select(func.count(User.id))).one()
            metrics["blogs"] = session.exec(select(func.count(Blog.id))).one()
            metrics["feedback"] = session.exec(select(func.count(Feedback.id))).one()
            metrics["transactions"] = session.exec(select(func.count(Transaction.id))).one()
            metrics["revenue_paise"] = int(
                session.exec(select(func.sum(Transaction.amount))).one() or 0
            )

            statuses = session.exec(
                select(Blog.status, func.count(Blog.id)).group_by(Blog.status)
            ).all()
            metrics["blogs_by_status"] = {status: count for status, count in statuses}

            total = int(metrics["blogs"]) or 0
            completed = int(metrics["blogs_by_status"].get("completed", 0))
            metrics["completion_rate"] = round(completed / total, 4) if total else 0.0
    except Exception as exc:  # pragma: no cover - depends on local DB state
        metrics["error"] = str(exc)

    print(json.dumps(metrics, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
