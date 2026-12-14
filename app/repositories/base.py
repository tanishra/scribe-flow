"""Repository primitives.

Repositories own query construction. Application services and HTTP adapters
ask repositories for aggregates instead of composing SQL directly.
"""

from __future__ import annotations

from sqlmodel import Session


class Repository:
    def __init__(self, session: Session) -> None:
        self.session = session
