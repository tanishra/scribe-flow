"""Place images, generate SEO metadata, and persist the final blog."""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from ...ports.events import emit_event
from ...ports.llm import LLM
from ...schemas.models import SEOData, State
from ...schemas.node_io import FinalizeInput, FinalizeOutput
from ...services import storage_service
from ...services.logging_service import logger


class FinalizeSeo:
    def __init__(self, llm: LLM) -> None:
        self.llm = llm

    async def __call__(self, state: State) -> dict:
        logger.info("--- REDUCER: FINALIZING BLOG START ---")
        await emit_event(
            "stage_started",
            {
                "stage": "finalize",
                "message": "Finalizing blog, integrating images, and optimizing SEO...",
            },
        )
        data = FinalizeInput.model_validate(state)
        plan = data.plan
        sections_map = {
            task_id: content for task_id, content in data.sections
        }
        image_results = data.image_results

        for placeholder, replacement, _success, task_id in image_results:
            if task_id in sections_map:
                logger.debug("Attaching %s to section %s", placeholder, task_id)
                sections_map[task_id] += f"\n\n{replacement}"
            elif sections_map:
                last_id = max(sections_map.keys())
                sections_map[last_id] += f"\n\n{replacement}"

        ordered_ids = sorted(sections_map.keys())
        body = "\n\n".join(sections_map[index] for index in ordered_ids).strip()
        final_md = f"# {plan.blog_title}\n\n{body}\n"

        logger.info("Generating SEO metadata...")
        try:
            seo_llm = self.llm.with_structured_output(SEOData)
            seo_result = await seo_llm.ainvoke(
                [
                    SystemMessage(
                        content=(
                            "You are an SEO expert. Generate a meta description "
                            "(150-160 chars) and comma-separated keywords for "
                            "the following blog post."
                        )
                    ),
                    HumanMessage(
                        content=(
                            f"Title: {plan.blog_title}\n\n"
                            f"Content Preview: {body[:3000]}"
                        )
                    ),
                ]
            )
            seo_data = seo_result.model_dump()
        except Exception as exc:
            logger.error("SEO generation failed: %s", exc)
            seo_data = {"meta_description": "", "keywords": ""}

        blog_key = storage_service.write_blog(
            data.user_id,
            data.job_id,
            final_md,
        )
        logger.info("Final blog written to %s", blog_key)

        await emit_event(
            "content_updated",
            {"stage": "final", "content": final_md},
        )
        await emit_event("seo_ready", seo_data)
        await emit_event(
            "thought",
            {"message": "Blog completely finished with all visuals integrated!"},
        )
        return FinalizeOutput(final=final_md, seo=seo_data).model_dump()
