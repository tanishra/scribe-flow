"""Generate one image and return its Markdown replacement."""

from __future__ import annotations

from ...domain.usage import record_usage
from ...observability.metrics import record_image_generation
from ...ports.events import emit_event
from ...ports.images import ImageGenerator
from ...schemas.node_io import ImageInput, ImageOutput
from ...services import storage_service
from ...services.logging_service import logger
from ...settings import Settings, get_settings


class GenerateImage:
    def __init__(
        self,
        image_generator: ImageGenerator,
        *,
        settings: Settings | None = None,
    ) -> None:
        self.image_generator = image_generator
        self.settings = settings or get_settings()

    async def __call__(self, payload: dict) -> dict:
        data = ImageInput.model_validate(payload)
        spec = data.spec
        user_id = data.user_id
        job_id = data.job_id

        logger.info("--- IMAGE WORKER START: %s ---", spec.filename)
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
                    user_id,
                    job_id,
                    spec.filename,
                    img_bytes,
                )
                record_usage(
                    provider="gemini",
                    model=self.settings.image_model,
                    operation="image",
                    image_count=1,
                    estimated_cost_usd=self.settings.image_cost_usd,
                )
                record_image_generation("gemini", "success")
                logger.debug("Saved image object %s", key)
                replacement_md = (
                    f"\n![{spec.alt}]"
                    f"({storage_service.asset_url(job_id, spec.filename)})\n"
                    f"*{spec.caption}*\n"
                )
                success = True
            except Exception as exc:
                record_image_generation("gemini", "failed")
                logger.warning(
                    "Image generation failed for %s: %s",
                    spec.filename,
                    exc,
                )
                replacement_md = (
                    f"\n> **[IMAGE GENERATION FAILED]** {spec.caption}\n"
                    f"> **Alt:** {spec.alt}\n"
                    f"> **Prompt:** {spec.prompt}\n"
                    f"> **Error:** {exc}\n"
                )
        else:
            record_image_generation("gemini", "cached")
            replacement_md = (
                f"\n![{spec.alt}]"
                f"({storage_service.asset_url(job_id, spec.filename)})\n"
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
        return ImageOutput(
            image_results=[
                (
                    spec.placeholder,
                    replacement_md,
                    success,
                    data.task_id,
                )
            ]
        ).model_dump()


ImageWorkerNode = GenerateImage
