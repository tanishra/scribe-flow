"""Legacy in-process generation path used when durable jobs are disabled."""

from __future__ import annotations

import asyncio
import os

from sqlmodel import Session

from ..database import get_session
from ..repositories.blogs import BlogRepository
from ..schemas.db_models import Blog
from ..services import generation_service, job_service
from ..services.credit_service import credit_service as credits
from ..services.generation_service import GenerationCancelled
from ..services.logging_service import logger
from . import runtime

generation_semaphore = runtime.generation_semaphore
running_tasks = runtime.running_tasks

# --- Background Task ---

async def publish_job_event(
    job_id: str,
    event_type: str,
    payload: dict,
) -> None:
    try:
        await runtime.get_container().events.publish(job_id, event_type, payload)
    except Exception as exc:
        logger.error(
            "Could not publish %s event for job %s: %s",
            event_type,
            job_id,
            exc,
        )


def _get_blog(session: Session, job_id: str) -> Blog | None:
    return BlogRepository(session).get(job_id)


def _blog_is_cancelled(job_id: str) -> bool:
    with next(get_session()) as session:
        blog = _get_blog(session, job_id)
        return bool(blog and blog.status == "abandoned")


def _blog_is_completed(job_id: str) -> bool:
    with next(get_session()) as session:
        blog = _get_blog(session, job_id)
        return bool(blog and blog.status == "completed")


def _cancel_in_process_job(job_id: str) -> None:
    with next(get_session()) as session:
        job = job_service.get_job(session, job_id)
        if job:
            job_service.cancel_job(session, job_id)
            return

        blog = _get_blog(session, job_id)
        if blog and blog.status in {"queued", "processing"}:
            credits.release(session, blog.user_id, job_id, commit=False)
            blog.status = "abandoned"
            blog.error = "Cancelled by user."
            session.add(blog)
            session.commit()


def _fail_in_process_job(job_id: str, error: str) -> None:
    with next(get_session()) as session:
        blog = _get_blog(session, job_id)
        if blog and blog.status not in {"abandoned", "completed"}:
            credits.release(session, blog.user_id, job_id, commit=False)
            blog.status = "failed"
            blog.error = error
            session.add(blog)
            session.commit()


async def generate_blog_task_streaming(
    job_id: str,
    topic: str,
    tone: str,
    user_id: int,
):
    """Legacy in-process path used when USE_DURABLE_JOBS is false."""
    async with generation_semaphore:
        logger.info(f"Worker {os.getpid()} - Streaming task started for Job ID: {job_id}")

        with next(get_session()) as session:
            db_blog = _get_blog(session, job_id)
            if db_blog:
                db_blog.status = "processing"
                db_blog.thoughts_json = "[]"
                db_blog.intermediate_content = ""
                session.add(db_blog)
                session.commit()

        await publish_job_event(
            job_id,
            "job_started",
            {"topic": topic, "tone": tone, "message": "Generation started."},
        )

        try:
            output = await generation_service.execute_generation(
                job_id,
                topic,
                tone,
                user_id,
                should_cancel=lambda: _blog_is_cancelled(job_id),
            )
            with next(get_session()) as session:
                blog = generation_service.finalize_blog_result(
                    session,
                    job_id,
                    output,
                    commit=False,
                )
                completed = bool(blog and blog.status == "completed")
                if completed:
                    credits.capture(
                        session,
                        blog.user_id,
                        job_id,
                        commit=False,
                    )
                session.commit()
            # The session is closed here, so use the value captured before
            # commit instead of touching the expired ORM instance.
            if completed:
                await publish_job_event(
                    job_id,
                    "job_completed",
                    {"status": "succeeded"},
                )
            else:
                error = "Generation completed but the blog result could not be persisted."
                _fail_in_process_job(job_id, error)
                await publish_job_event(
                    job_id,
                    "job_failed",
                    {"status": "failed", "error": error},
                )
        except GenerationCancelled:
            logger.warning(f"Worker {os.getpid()} - Job {job_id} was CANCELLED mid-execution.")
            already_cancelled = _blog_is_cancelled(job_id)
            _cancel_in_process_job(job_id)
            if not already_cancelled:
                await publish_job_event(
                    job_id,
                    "job_cancelled",
                    {"status": "cancelled"},
                )
        except asyncio.CancelledError:
            logger.warning(f"Worker {os.getpid()} - Job {job_id} was CANCELLED mid-execution.")
            already_cancelled = _blog_is_cancelled(job_id)
            _cancel_in_process_job(job_id)
            if not already_cancelled:
                await publish_job_event(
                    job_id,
                    "job_cancelled",
                    {"status": "cancelled"},
                )
        except Exception as e:
            logger.error(f"Error in streaming job {job_id}: {str(e)}", exc_info=True)
            if _blog_is_completed(job_id):
                logger.warning(
                    "Job %s errored after completion; keeping the completed result.",
                    job_id,
                )
                await publish_job_event(
                    job_id,
                    "job_completed",
                    {"status": "succeeded"},
                )
                return
            _fail_in_process_job(job_id, str(e))
            await publish_job_event(
                job_id,
                "job_failed",
                {"status": "failed", "error": str(e)},
            )
        finally:
            running_tasks.pop(job_id, None)


