"""System clock adapter."""

from __future__ import annotations

from datetime import datetime

from ..utils.time import utcnow


class SystemClock:
    def now(self) -> datetime:
        return utcnow()
