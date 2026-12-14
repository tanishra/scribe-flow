import pytest
from sqlmodel import select

from app.application.use_cases.generate_blog import GenerateBlog
from app.database import get_session
from app.schemas.db_models import Job
from app.settings import get_settings
from tests.fakes import InMemoryQueue
from tests.helpers import create_user


@pytest.mark.asyncio
async def test_generate_blog_use_case_enqueues_with_a_fake_queue(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "use_durable_jobs", True)
    user = create_user(credits_left=3)
    queue = InMemoryQueue()

    with next(get_session()) as session:
        result = await GenerateBlog(
            session,
            user,
            queue,
            settings=settings,
        ).execute(
            "Use case wiring",
            "Technical",
            "use-case-key",
        )

    assert result.status == "queued"
    assert result.job_id
    assert result.stream_token
    assert queue.enqueued == [(result.job_id, 0, None)]

    with next(get_session()) as session:
        job = session.exec(
            select(Job).where(Job.job_id == result.job_id)
        ).one()
    assert job.idempotency_key == "use-case-key"
    assert job.user_id == user.id


@pytest.mark.asyncio
async def test_generate_blog_redacts_pii_from_the_prompt(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "use_durable_jobs", True)
    user = create_user(credits_left=3)
    queue = InMemoryQueue()

    with next(get_session()) as session:
        result = await GenerateBlog(
            session,
            user,
            queue,
            settings=settings,
        ).execute(
            "Contact user@example.com about API design",
            "Technical",
            "pii-key",
        )

    with next(get_session()) as session:
        job = session.exec(
            select(Job).where(Job.job_id == result.job_id)
        ).one()
    assert "user@example.com" not in job.topic
    assert "[redacted-email]" in job.topic
