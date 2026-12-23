"""Decide where images belong and assign safe deterministic filenames."""

from __future__ import annotations

import json

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Send

from ...ports.events import emit_event
from ...ports.ids import IdGenerator
from ...ports.llm import LLM
from ...prompts.style import IMAGE_STYLE_GUIDE
from ...prompts.templates import DECIDE_IMAGES_SYSTEM
from ...schemas.models import ImageDecisionList, State
from ...schemas.node_io import DecideImagesInput, DecideImagesOutput
from ...services.logging_service import logger
from ...settings import Settings, get_settings


class DecideImages:
    def __init__(
        self,
        llm: LLM,
        ids: IdGenerator,
        *,
        settings: Settings | None = None,
    ) -> None:
        self.llm = llm
        self.ids = ids
        self.settings = settings or get_settings()

    async def __call__(self, state: State) -> dict:
        if self.settings.job_image_budget <= 0:
            return DecideImagesOutput().model_dump()
        logger.info("--- REDUCER: DECIDING IMAGES START (Optimized) ---")
        await emit_event(
            "stage_started",
            {
                "stage": "images",
                "message": "Visual Strategist is deciding on image placements...",
            },
        )
        data = DecideImagesInput.model_validate(
            {
                **state,
                "content": state.get("edited_md") or state.get("merged_md", ""),
            }
        )
        tasks_summary = [
            {"id": task.id, "title": task.title, "goal": task.goal}
            for task in data.plan.tasks
        ]

        try:
            structured_llm = self.llm.with_structured_output(ImageDecisionList)
            result = await structured_llm.ainvoke(
                [
                    SystemMessage(content=DECIDE_IMAGES_SYSTEM),
                    HumanMessage(
                        content=(
                            f"Blog Plan:\n{json.dumps(tasks_summary, indent=2)}\n\n"
                            f"Final article:\n{data.content[:12000]}"
                        )
                    ),
                ]
            )
            image_mappings = []
            for decision in result.decisions:
                mapping = decision.model_dump()
                # Never trust the model with a filesystem name or path.
                mapping["filename"] = f"{self.ids.new_id()}.png"
                mapping["prompt"] = (
                    f"{mapping.get('prompt', '')}\n\n"
                    f"Style guide: {IMAGE_STYLE_GUIDE}"
                )
                image_mappings.append(mapping)
            image_mappings = image_mappings[: self.settings.job_image_budget]
            logger.info("AI decided on %s visual placements.", len(image_mappings))
            await emit_event(
                "image_planned",
                {
                    "images": [
                        {
                            "filename": image["filename"],
                            "alt": image.get("alt"),
                            "caption": image.get("caption"),
                            "task_id": image.get("task_id"),
                        }
                        for image in image_mappings
                    ]
                },
            )
            return DecideImagesOutput(image_specs=image_mappings).model_dump()
        except Exception as exc:
            logger.error("Failed to decide images: %s", exc)
            return DecideImagesOutput().model_dump()

    def fanout(self, state: State):
        specs = state.get("image_specs", [])
        if not specs:
            logger.info("No images to generate. Finalizing.")
            return "finalize_blog"

        logger.info("Fanning out %s Image Tasks to workers.", len(specs))
        return [
            Send(
                "image_worker",
                {
                    "spec": spec,
                    "topic": state["topic"],
                    "task_id": spec.get("task_id"),
                    "user_id": state.get("user_id", 0),
                    "job_id": state.get("job_id", ""),
                },
            )
            for spec in specs
        ]
