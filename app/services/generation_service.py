"""Shared generation loop used by the in-process path and the worker."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from sqlmodel import Session

from ..container import Container, get_container
from ..database import get_session
from ..domain.jobs import JobCancelled
from ..main import run_workflow
from ..ports.events import bind_events, reset_events
from ..repositories.blogs import BlogRepository
from ..schemas.db_models import Blog
from ..services import storage_service

CancelCheck = Callable[[], bool]
GenerationCancelled = JobCancelled


class OutlineApprovalRequired(RuntimeError):
    def __init__(self, payload):
        super().__init__("Outline approval is required before generation can continue.")
        self.payload = payload


@dataclass
class GenerationOutput:
    job_id: str = ""
    latency_ms: int = 0
    variant: str = "control"
    plan: Any = None
    evidence: list[Any] = field(default_factory=list)
    image_specs: list[Any] = field(default_factory=list)
    seo: dict[str, Any] = field(default_factory=dict)
    quality: dict[str, Any] = field(default_factory=dict)
    final: Optional[str] = None
    thoughts: list[str] = field(default_factory=list)


def _jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, dict):
        return value
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    return value


async def execute_generation(
    job_id: str,
    topic: str,
    tone: str,
    user_id: int,
    *,
    should_cancel: Optional[CancelCheck] = None,
    container: Container | None = None,
    resume: bool = False,
    approval: dict | bool | None = None,
) -> GenerationOutput:
    """Run the graph under an event-log context and return the final state."""
    if should_cancel and should_cancel():
        raise GenerationCancelled()

    resolved = container or get_container()
    token = bind_events(job_id, resolved.events, should_cancel=should_cancel)
    try:
        final_state = await run_workflow(
            topic,
            tone=tone,
            user_id=user_id,
            job_id=job_id,
            container=resolved,
            resume=resume,
            approval=approval,
        )
    finally:
        reset_events(token)

    if final_state.get("__interrupt__"):
        raise OutlineApprovalRequired(final_state["__interrupt__"])

    output = GenerationOutput(
        job_id=job_id,
        plan=final_state.get("plan"),
        evidence=final_state.get("evidence", []),
        image_specs=final_state.get("image_specs", []),
        seo=final_state.get("seo", {}),
        quality=final_state.get("quality", {}),
        final=final_state.get("final"),
    )

    if not output.plan and not output.final:
        with next(get_session()) as session:
            blog = BlogRepository(session).get(job_id)
            if blog and blog.status == "completed":
                return output
        raise RuntimeError("Workflow finished but returned no output.")

    return output


def finalize_blog_result(
    session: Session,
    job_id: str,
    output: GenerationOutput,
    *,
    commit: bool = True,
) -> Blog | None:
    """Persist a completed result. Never overwrite a cancelled blog."""
    blog = BlogRepository(session).get(job_id)
    if not blog:
        return None
    if blog.status in {"abandoned", "failed"}:
        return blog

    plan = output.plan
    raw_title = "Unknown Title"
    if plan:
        raw_title = (
            plan.blog_title
            if hasattr(plan, "blog_title")
            else (plan.get("blog_title", "Unknown Title") if isinstance(plan, dict) else "Unknown Title")
        )

    image_specs = [_jsonable(spec) for spec in output.image_specs]
    image_urls = [
        storage_service.asset_url(job_id, spec["filename"])
        for spec in image_specs
        if isinstance(spec, dict) and spec.get("filename")
    ]

    blog.status = "completed"
    blog.title = raw_title
    blog.download_url = f"/api/v1/blogs/{job_id}/content"
    if plan:
        blog.plan_json = json.dumps(_jsonable(plan))
    if output.evidence:
        blog.evidence_json = json.dumps(_jsonable(output.evidence))
    if image_urls:
        blog.images_json = json.dumps(image_urls)
    seo_data = _jsonable(output.seo) if output.seo else {}
    if isinstance(seo_data, dict):
        blog.meta_description = seo_data.get("meta_description", blog.meta_description)
        blog.keywords = seo_data.get("keywords", blog.keywords)
        blog.slug = seo_data.get("slug", blog.slug)
        blog.seo_json = json.dumps(seo_data)
    if output.quality:
        blog.quality_json = json.dumps(output.quality)
    if output.thoughts:
        blog.thoughts_json = json.dumps(output.thoughts)
    if output.final:
        blog.intermediate_content = output.final
    blog.error = None
    session.add(blog)
    if commit:
        session.commit()
        session.refresh(blog)
    return blog
