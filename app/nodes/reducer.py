import json

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Send

from ..ports.events import emit_event
from ..ports.ids import IdGenerator
from ..ports.images import ImageGenerator
from ..ports.llm import LLM
from ..prompts.templates import DECIDE_IMAGES_SYSTEM
from ..schemas.models import ImageSpec, SEOData, State
from ..services import storage_service
from ..services.logging_service import logger


class ImageWorkerNode:
    """Standalone worker for generating a single image in parallel."""

    def __init__(self, image_generator: ImageGenerator):
        self.image_generator = image_generator

    async def __call__(self, payload: dict) -> dict:
        spec = ImageSpec(**payload["spec"])
        user_id = int(payload.get("user_id") or 0)
        job_id = str(payload.get("job_id") or "")

        logger.info(f"--- IMAGE WORKER START: {spec.filename} ---")
        await emit_event(
            "stage_started",
            {
                "stage": "image",
                "filename": spec.filename,
                "message": f"Generating image: {spec.alt}",
            },
        )

        exists = storage_service.image_exists(user_id, job_id, spec.filename)
        replacement_md = ""
        success = False

        if not exists:
            try:
                img_bytes = await self.image_generator.generate(spec.prompt)
                key = storage_service.write_image_bytes(
                    user_id, job_id, spec.filename, img_bytes
                )
                logger.debug(f"Saved image object {key}")
                replacement_md = (
                    f"\n![{spec.alt}]({storage_service.asset_url(job_id, spec.filename)})\n"
                    f"*{spec.caption}*\n"
                )
                success = True
            except Exception as e:
                logger.warning(f"Image generation failed for {spec.filename}: {e}")
                replacement_md = (
                    f"\n> **[IMAGE GENERATION FAILED]** {spec.caption}\n"
                    f"> **Alt:** {spec.alt}\n"
                    f"> **Prompt:** {spec.prompt}\n"
                    f"> **Error:** {e}\n"
                )
        else:
            replacement_md = (
                f"\n![{spec.alt}]({storage_service.asset_url(job_id, spec.filename)})\n"
                f"*{spec.caption}*\n"
            )
            success = True

        await emit_event(
            "thought",
            {
                "message": (
                    f"Image generated: {spec.alt}"
                    if success
                    else f"Image generation failed: {spec.alt}"
                )
            },
        )
        return {
            "image_results": [(spec.placeholder, replacement_md, success, payload.get("task_id"))]
        }

class ReducerNode:
    def __init__(self, llm: LLM, ids: IdGenerator):
        self.llm = llm
        self.ids = ids

    async def merge_content(self, state: State) -> dict:
        logger.info("--- REDUCER: MERGING CONTENT START ---")
        await emit_event(
            "stage_started",
            {
                "stage": "merge",
                "message": "Merging all drafted sections into a unified draft...",
            },
        )
        plan = state["plan"]
        ordered_sections = [md for _, md in sorted(state["sections"], key=lambda x: x[0])]
        logger.info(f"Merging {len(ordered_sections)} sections into final blog.")
        body = "\n\n".join(ordered_sections).strip()
        merged_md = f"# {plan.blog_title}\n\n{body}\n"
        await emit_event(
            "content_updated",
            {"stage": "merge", "content": merged_md},
        )
        return {"merged_md": merged_md}

    async def decide_images(self, state: State) -> dict:
        logger.info("--- REDUCER: DECIDING IMAGES START (Optimized) ---")
        await emit_event(
            "stage_started",
            {
                "stage": "images",
                "message": "Visual Strategist is deciding on image placements...",
            },
        )
        plan = state["plan"]
        
        tasks_summary = [{"id": t.id, "title": t.title, "goal": t.goal} for t in plan.tasks]
        
        try:
            from ..schemas.models import ImageDecisionList
            structured_llm = self.llm.with_structured_output(ImageDecisionList)
            
            result = await structured_llm.ainvoke(
                [
                    SystemMessage(content=DECIDE_IMAGES_SYSTEM),
                    HumanMessage(content=f"Blog Plan:\n{json.dumps(tasks_summary, indent=2)}"),
                ]
            )
            
            image_mappings = []
            for decision in result.decisions:
                mapping = decision.model_dump()
                # Never trust the model with a filesystem name or path.
                mapping["filename"] = f"{self.ids.new_id()}.png"
                image_mappings.append(mapping)
            logger.info(f"AI decided on {len(image_mappings)} visual placements.")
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

            return {"image_specs": image_mappings}
        except Exception as e:
            logger.error(f"Failed to decide images: {e}")
            return {"image_specs": []}

    def fanout_images(self, state: State):
        """Dynamic fanout to parallel Image Workers."""
        specs = state.get("image_specs", [])
        if not specs:
            logger.info("No images to generate. Finalizing.")
            return "finalize_blog"
            
        logger.info(f"Fanning out {len(specs)} Image Tasks to workers.")
        return [
            Send(
                "image_worker",
                {
                    "spec": s,
                    "topic": state["topic"],
                    "task_id": s.get("task_id"),
                    "user_id": state.get("user_id", 0),
                    "job_id": state.get("job_id", ""),
                },
            )
            for s in specs
        ]

    async def finalize_blog(self, state: State) -> dict:
        """Collects results, places images, and generates SEO data."""
        logger.info("--- REDUCER: FINALIZING BLOG START ---")
        await emit_event(
            "stage_started",
            {
                "stage": "finalize",
                "message": "Finalizing blog, integrating images, and optimizing SEO...",
            },
        )
        plan = state["plan"]
        sections_map = {task_id: content for task_id, content in state["sections"]}
        image_results = state.get("image_results", [])

        # Place images
        for placeholder, replacement, _success, task_id in image_results:
            if task_id in sections_map:
                logger.debug(f"Attaching {placeholder} to section {task_id}")
                sections_map[task_id] += f"\n\n{replacement}"
            else:
                if sections_map:
                    last_id = max(sections_map.keys())
                    sections_map[last_id] += f"\n\n{replacement}"

        ordered_ids = sorted(sections_map.keys())
        body = "\n\n".join([sections_map[i] for i in ordered_ids]).strip()
        final_md = f"# {plan.blog_title}\n\n{body}\n"

        # SEO Generation
        logger.info("Generating SEO metadata...")
        try:
            seo_llm = self.llm.with_structured_output(SEOData)
            seo_result = await seo_llm.ainvoke(
                [
                    SystemMessage(content="You are an SEO expert. Generate a meta description (150-160 chars) and comma-separated keywords for the following blog post."),
                    HumanMessage(content=f"Title: {plan.blog_title}\n\nContent Preview: {body[:3000]}"),
                ]
            )
            seo_data = seo_result.model_dump()
        except Exception as e:
            logger.error(f"SEO generation failed: {e}")
            seo_data = {"meta_description": "", "keywords": ""}

        try:
            blog_key = storage_service.write_blog(
                int(state.get("user_id") or 0),
                str(state.get("job_id") or ""),
                final_md,
            )
            logger.info(f"Final blog written to {blog_key}")
        except Exception as e:
            logger.error(f"Failed to write final blog file: {e}")
            raise

        await emit_event(
            "content_updated",
            {"stage": "final", "content": final_md},
        )
        await emit_event("seo_ready", seo_data)
        await emit_event(
            "thought",
            {"message": "Blog completely finished with all visuals integrated!"},
        )
        return {"final": final_md, "seo": seo_data}
