"""Redis/Arq adapter for the queue port."""

from __future__ import annotations

from ..services import queue_service


class RedisQueue:
    async def enqueue_generation(
        self,
        job_id: str,
        attempt: int = 0,
        defer_seconds: float | None = None,
    ) -> bool:
        return await queue_service.enqueue_generation_job(
            job_id,
            attempt,
            defer_seconds,
        )

    async def enqueue_recovery(
        self,
        job_id: str,
        defer_seconds: float | None = None,
    ) -> bool:
        return await queue_service.enqueue_recovery_job(job_id, defer_seconds)

    async def enqueue_publication(
        self,
        publication_id: int,
        defer_seconds: float | None = None,
        *,
        suffix: str = "",
    ) -> bool:
        return await queue_service.enqueue_publication_job(
            publication_id,
            defer_seconds,
            suffix=suffix,
        )

    async def stats(self) -> tuple[int, float]:
        return await queue_service.queue_stats()

    async def ready(self) -> bool:
        return await queue_service.queue_ready()

    async def close(self) -> None:
        await queue_service.close_pool()
