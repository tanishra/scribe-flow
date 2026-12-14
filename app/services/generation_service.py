"""Shared generation loop used by the in-process path and the worker."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional

from sqlmodel import Session, select

from ..database import get_session
from ..main import stream_run
from ..schemas.db_models import Blog
from ..services import storage_service
from ..services.logging_service import logger

EventPublisher = Callable[[str, Any], Awaitable[None]]
CancelCheck = Callable[[], bool]


class GenerationCancelled(Exception):
    """Raised when a job should stop because it was cancelled."""


@dataclass
class GenerationOutput:
    plan: Any = None
    evidence: list[Any] = field(default_factory=list)
    image_specs: list[Any] = field(default_factory=list)
    seo: dict[str, Any] = field(default_factory=dict)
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


def _persist_thoughts(job_id: str, thoughts: list[str]) -> None:
    with next(get_session()) as session:
        blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
        if blog:
            blog.thoughts_json = json.dumps(thoughts)
            session.add(blog)
            session.commit()


def _persist_content(job_id: str, content: str) -> None:
    with next(get_session()) as session:
        blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
        if blog:
            blog.intermediate_content = content
            session.add(blog)
            session.commit()


async def execute_generation(
    job_id: str,
    topic: str,
    tone: str,
    user_id: int,
    *,
    publish: Optional[EventPublisher] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> GenerationOutput:
    """Run the graph, persist progress, and return the final state."""
    output = GenerationOutput()

    if should_cancel and should_cancel():
        raise GenerationCancelled()

    async for event_type, event_data in stream_run(
        topic,
        tone=tone,
        user_id=user_id,
        job_id=job_id,
    ):
        if should_cancel and should_cancel():
            raise GenerationCancelled()

        if publish:
            try:
                await publish(event_type, event_data)
            except Exception as exc:
                logger.warning("Event publish failed for job %s: %s", job_id, exc)

        if event_type == "thought":
            output.thoughts.append(str(event_data))
            _persist_thoughts(job_id, output.thoughts)
        elif event_type in {"plan", "evidence", "image_specs", "seo"}:
            setattr(output, event_type, event_data)
        elif event_type == "content":
            output.final = str(event_data)
            _persist_content(job_id, output.final)
        elif event_type == "complete":
            if isinstance(event_data, dict):
                output.plan = event_data.get("plan", output.plan)
                output.evidence = event_data.get("evidence", output.evidence)
                output.image_specs = event_data.get("image_specs", output.image_specs)
                output.seo = event_data.get("seo", output.seo)
                output.final = event_data.get("final", output.final)
            break

    if not output.plan and not output.final:
        with next(get_session()) as session:
            blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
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
    blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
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
    blog.thoughts_json = json.dumps(output.thoughts)
    if output.final:
        blog.intermediate_content = output.final
    blog.error = None
    session.add(blog)
    if commit:
        session.commit()
        session.refresh(blog)
    return blog
