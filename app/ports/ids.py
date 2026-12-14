"""Identifier port for deterministic tests and future Snowflake IDs."""

from __future__ import annotations

from typing import Protocol


class IdGenerator(Protocol):
    def new_id(self) -> str: ...
