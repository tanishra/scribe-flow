"""Merge drafted sections into one Markdown document."""

from __future__ import annotations

from ...ports.events import emit_event
from ...schemas.models import State
from ...services.logging_service import logger


class MergeContent:
    async def __call__(self, state: State) -> dict:
        logger.info("--- REDUCER: MERGING CONTENT START ---")
        await emit_event(
            "stage_started",
            {
                "stage": "merge",
                "message": "Merging all drafted sections into a unified draft...",
            },
        )
        plan = state["plan"]
        ordered_sections = [
            markdown
            for _, markdown in sorted(state["sections"], key=lambda item: item[0])
        ]
        logger.info("Merging %s sections into final blog.", len(ordered_sections))
        body = "\n\n".join(ordered_sections).strip()
        merged_md = f"# {plan.blog_title}\n\n{body}\n"
        await emit_event(
            "content_updated",
            {"stage": "merge", "content": merged_md},
        )
        return {"merged_md": merged_md}
