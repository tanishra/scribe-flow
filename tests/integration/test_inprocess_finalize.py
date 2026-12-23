import uuid

import pytest
from sqlmodel import select

from app.api import inprocess
from app.database import get_session
from app.schemas.db_models import Blog, User
from app.services.credit_service import credit_service
from app.services.generation_service import GenerationOutput


@pytest.mark.asyncio
async def test_inprocess_completion_survives_session_close(monkeypatch) -> None:
    suffix = uuid.uuid4().hex[:10]
    user = User(email=f"inprocess-{suffix}@example.com", full_name="Test")
    with next(get_session()) as session:
        session.add(user)
        session.commit()
        session.refresh(user)
        user_id = user.id or 0
        credit_service.ensure_account(session, user_id, commit=True)
        blog = Blog(
            job_id=f"inprocess-job-{suffix}",
            user_id=user_id,
            topic="Test topic",
            status="processing",
        )
        session.add(blog)
        session.commit()
        job_id = blog.job_id

    events: list[str] = []

    async def fake_publish(job_id_, event_type, payload):
        events.append(event_type)

    async def fake_execute(job_id_, topic, tone, user_id, **kwargs):
        return GenerationOutput(job_id=job_id_, final="Completed body.")

    monkeypatch.setattr(inprocess, "publish_job_event", fake_publish)
    monkeypatch.setattr(inprocess.generation_service, "execute_generation", fake_execute)
    monkeypatch.setattr(inprocess.credits, "capture", lambda *args, **kwargs: None)

    await inprocess.generate_blog_task_streaming(
        job_id, "Test topic", "Professional", user_id
    )

    assert events == ["job_started", "job_completed"]
    with next(get_session()) as session:
        saved = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
        assert saved is not None
        assert saved.status == "completed"
