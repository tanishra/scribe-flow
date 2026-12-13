"""Append-only audit records for sensitive actions.

Never put credential values, tokens, or other secrets in ``metadata``; audit
rows are readable by admins and are expected to be safe to export.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from sqlmodel import Session, select

from ..schemas.db_models import AuditLog


def record(
    db: Session,
    *,
    actor_id: Optional[int],
    action: str,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
    commit: bool = False,
) -> AuditLog:
    """Add an audit row. Callers usually commit with the action they audit."""
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        metadata_json=json.dumps(metadata or {}, default=str, sort_keys=True),
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry


def list_entries(db: Session, limit: int = 100, offset: int = 0) -> list[AuditLog]:
    return list(
        db.exec(
            select(AuditLog)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )
