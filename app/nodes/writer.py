"""Sequential section writer with previous/next context."""

from __future__ import annotations

import asyncio

from ..ports.events import emit_event
from ..schemas.node_io import SectionWriterInput
from ..services.logging_service import logger
from ..settings import Settings, get_settings
from .worker import WorkerNode


class WriteSections:
    def __init__(
        self,
        worker: WorkerNode,
        *,
        settings: Settings | None = None,
    ) -> None:
        self.worker = worker
        self.settings = settings or get_settings()

    async def __call__(self, state: dict) -> dict:
        data = SectionWriterInput.model_validate(state)
        tasks = sorted(data.plan.tasks, key=lambda task: task.id)
        sections: list[tuple[int, str]] = []

        await emit_event(
            "stage_started",
            {
                "stage": "writing",
                "message": f"Writing {len(tasks)} sections in order...",
            },
        )

        for index, task in enumerate(tasks):
            previous = sections[-1][1] if sections else ""
            previous_ending = previous[-400:].strip()
            next_goal = tasks[index + 1].goal if index + 1 < len(tasks) else ""
            payload = {
                "task": task.model_dump(),
                "plan": data.plan.model_dump(),
                "topic": data.topic,
                "mode": data.mode,
                "evidence": [
                    item.model_dump() for item in data.evidence
                ],
                "previous_ending": previous_ending,
                "next_goal": next_goal,
            }
            logger.info(
                "Writing section %s/%s: %s",
                index + 1,
                len(tasks),
                task.title,
            )
            result = await asyncio.wait_for(
                self.worker(payload),
                timeout=self.settings.graph_node_timeout_seconds,
            )
            sections.extend(result.get("sections", []))

        return {"sections": sections}
