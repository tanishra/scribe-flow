"""UTC time helpers and a timezone-aware SQLAlchemy datetime type.

The application works with timezone-aware UTC datetimes. SQLite has no native
timezone type and existing Postgres columns are ``timestamp without time zone``,
so the type decorator stores naive UTC and re-attaches UTC on read. This keeps
old databases compatible while removing naive/aware comparison bugs in Python.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.types import DateTime, TypeDecorator


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
