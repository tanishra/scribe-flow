"""Job-queue port shared by the API, workers, and health checks."""

from __future__ import annotations

from typing import Protocol


class QueueUnavailable(RuntimeError):
    """Raised when the queue cannot accept or serve jobs."""


class Queue(Protocol):
    async def enqueue_generation(
        self,
        job_id: str,
        attempt: int = 0,
        defer_seconds: float | None = None,
    ) -> bool: ...

    async def enqueue_recovery(
        self,
        job_id: str,
        defer_seconds: float | None = None,
    ) -> bool: ...

    async def enqueue_publication(
        self,
        publication_id: int,
        defer_seconds: float | None = None,
        *,
        suffix: str = "",
    ) -> bool: ...

    async def stats(self) -> tuple[int, float]:
        """Return queued job count and oldest queued age in seconds."""
        ...

    async def ready(self) -> bool: ...

    async def close(self) -> None: ...
