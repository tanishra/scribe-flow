"""Merge drafted sections into one Markdown document."""

from __future__ import annotations

from ...ports.events import emit_event
from ...schemas.models import State
from ...schemas.node_io import MergeInput, MergeOutput
from ...services.logging_service import logger
from ...utils.markdown import normalize_markdown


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
        data = MergeInput.model_validate(state)
        ordered_sections = [
            markdown
            for _, markdown in sorted(data.sections, key=lambda item: item[0])
        ]
        logger.info("Merging %s sections into final blog.", len(ordered_sections))
        body = normalize_markdown("\n\n".join(ordered_sections).strip())
        merged_md = f"# {data.plan.blog_title}\n\n{body}\n"
        await emit_event(
            "content_updated",
            {"stage": "merge", "content": merged_md},
        )
        return MergeOutput(merged_md=merged_md).model_dump()
