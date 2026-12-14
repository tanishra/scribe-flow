"""Moderation and PII checks used before publishing."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from ..ports.moderation import Moderation, ModerationResult

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(
    r"(?<![A-Za-z0-9])\+?\d[\d\s().-]{7,}\d(?![A-Za-z0-9])"
)
_SSN = re.compile(r"(?<![A-Za-z0-9])\d{3}-\d{2}-\d{4}(?![A-Za-z0-9])")
_CARD = re.compile(
    r"(?<![A-Za-z0-9])(?:\d[ -]*?){13,16}(?![A-Za-z0-9])"
)


@dataclass
class ModerationReport:
    flagged: bool
    categories: dict[str, float] = field(default_factory=dict)
    pii: list[str] = field(default_factory=list)
    provider: str = "local"


def detect_pii(text: str) -> list[str]:
    findings: list[str] = []
    if _EMAIL.search(text or ""):
        findings.append("email")
    if _SSN.search(text or ""):
        findings.append("ssn")
    if _CARD.search(text or ""):
        findings.append("card")
    if _PHONE.search(text or ""):
        findings.append("phone")
    return findings


def redact_pii(text: str) -> str:
    text = _EMAIL.sub("[redacted-email]", text)
    text = _SSN.sub("[redacted-ssn]", text)
    text = _CARD.sub("[redacted-card]", text)
    text = _PHONE.sub("[redacted-phone]", text)
    return text


class ModerationService:
    def __init__(self, adapter: Optional[Moderation] = None) -> None:
        self.adapter = adapter

    async def scan(self, text: str) -> ModerationReport:
        pii = detect_pii(text)
        result = (
            await self.adapter.check(text)
            if self.adapter
            else ModerationResult(flagged=False)
        )
        return ModerationReport(
            flagged=bool(result.flagged or pii),
            categories=result.categories,
            pii=pii,
            provider=result.provider,
        )
