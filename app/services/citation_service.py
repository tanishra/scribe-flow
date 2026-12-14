"""Stable evidence IDs, citation extraction, and URL liveness checks."""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from typing import Awaitable, Callable, Iterable

from ..schemas.models import EvidenceItem

UrlChecker = Callable[[str, float], Awaitable[bool]]


def evidence_id(url: str) -> str:
    digest = hashlib.sha256((url or "").strip().encode("utf-8")).hexdigest()
    return f"E{digest[:10]}"


@dataclass(frozen=True)
class CitationEntry:
    id: str
    evidence: EvidenceItem


class CitationRegistry:
    def __init__(self, entries: Iterable[CitationEntry]) -> None:
        self._entries = {entry.id: entry for entry in entries}

    @classmethod
    def build(cls, evidence: Iterable[EvidenceItem]) -> "CitationRegistry":
        entries: list[CitationEntry] = []
        seen: set[str] = set()
        for item in evidence:
            if not item.url:
                continue
            identifier = evidence_id(item.url)
            if identifier in seen:
                continue
            seen.add(identifier)
            entries.append(CitationEntry(id=identifier, evidence=item))
        return cls(entries)

    def get(self, identifier: str) -> EvidenceItem | None:
        entry = self._entries.get(identifier)
        return entry.evidence if entry else None

    def ids(self) -> set[str]:
        return set(self._entries)

    def entries(self) -> list[CitationEntry]:
        return list(self._entries.values())

    def format_for_prompt(self) -> str:
        lines = []
        for entry in self._entries.values():
            evidence = entry.evidence
            lines.append(
                f"[{entry.id}] {evidence.title} | {evidence.url} | "
                f"{evidence.published_at or 'date:unknown'} | "
                f"{(evidence.snippet or '')[:300]}"
            )
        return "\n".join(lines)


async def check_url_liveness(
    urls: Iterable[str],
    *,
    checker: UrlChecker,
    timeout: float = 3.0,
) -> dict[str, bool]:
    unique = sorted({url for url in urls if url})
    if not unique:
        return {}
    results = await asyncio.gather(
        *(checker(url, timeout) for url in unique),
        return_exceptions=True,
    )
    return {
        url: bool(result) if not isinstance(result, Exception) else False
        for url, result in zip(unique, results, strict=True)
    }
