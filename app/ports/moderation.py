"""Content moderation port."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ModerationResult:
    flagged: bool
    categories: dict[str, float] = field(default_factory=dict)
    provider: str = "disabled"


class Moderation(Protocol):
    async def check(self, text: str) -> ModerationResult: ...
