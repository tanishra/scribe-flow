"""Place images, generate SEO metadata, and persist the final blog."""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from ...domain.llm_roles import llm_role
from ...domain.values import Slug
from ...ports.events import emit_event
from ...ports.llm import LLM
from ...prompts.templates import SEO_SYSTEM
from ...schemas.models import SEOData, State
from ...schemas.node_io import FinalizeInput, FinalizeOutput
from ...services import storage_service
from ...services.logging_service import logger
from ...services.quality_service import build_article_schema
from ...utils.markdown import normalize_markdown
from ...settings import Settings, get_settings


class FinalizeSeo:
    def __init__(
        self,
        llm: LLM,
        *,
        settings: Settings | None = None,
    ) -> None:
        self.llm = llm
        self.settings = settings or get_settings()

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
        sections_map = {task_id: content for task_id, content in data.sections}
        image_results = data.image_results

        for placeholder, replacement, _success, task_id in image_results:
            if task_id in sections_map:
                logger.debug("Attaching %s to section %s", placeholder, task_id)
                sections_map[task_id] += f"\n\n{replacement}"
            elif sections_map:
                last_id = max(sections_map.keys())
                sections_map[last_id] += f"\n\n{replacement}"

        ordered_ids = sorted(sections_map.keys())
        body = normalize_markdown(
            "\n\n".join(sections_map[index] for index in ordered_ids).strip()
        )
        final_md = f"# {plan.blog_title}\n\n{body}\n"

        logger.info("Generating SEO metadata from the full article...")
        fallback_keywords = ", ".join(sorted({tag for task in plan.tasks for tag in task.tags}))
        try:
            seo_llm = self.llm.with_structured_output(SEOData)
            with llm_role("seo"):
                seo_result = await seo_llm.ainvoke(
                    [
                        SystemMessage(content=SEO_SYSTEM),
                        HumanMessage(
                            content=(
                                f"Title: {plan.blog_title}\n"
                                f"Audience: {plan.audience}\n"
                                f"Tone: {plan.tone}\n"
                                f"Blog kind: {plan.blog_kind}\n\n"
                                f"Full article:\n{body}"
                            )
                        ),
                    ]
                )
            slug = seo_result.slug or Slug.from_text(plan.blog_title).value
            seo_data = seo_result.model_dump()
            seo_data["slug"] = Slug(slug).value
            seo_data["schema_markup"] = build_article_schema(
                title=plan.blog_title,
                description=seo_data.get("meta_description", ""),
                slug=seo_data["slug"],
                keywords=seo_data.get("keywords", ""),
                canonical_url=self.settings.share_url(data.job_id),
            )
        except Exception as exc:
            logger.error("SEO generation failed: %s", exc)
            slug = Slug.from_text(plan.blog_title).value
            seo_data = {
                "meta_description": "",
                "keywords": fallback_keywords,
                "slug": slug,
                "keyword_clusters": [],
                "schema_markup": build_article_schema(
                    title=plan.blog_title,
                    description="",
                    slug=slug,
                    keywords=fallback_keywords,
                    canonical_url=self.settings.share_url(data.job_id),
                ),
            }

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
        return FinalizeOutput(
            final=final_md,
            seo=seo_data,
            quality=data.quality,
        ).model_dump()
