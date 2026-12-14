import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from arq import Retry
from sqlmodel import select

import app.api as api_module
from app.database import get_session
from app.ports.queue import QueueUnavailable
from app.schemas.db_models import Blog, Job, User
from app.services import generation_service, job_service
from app.services.generation_service import GenerationOutput
from tests.fakes import InMemoryEventBus
from tests.helpers import auth_headers, create_user
from workers import generation_worker, reaper


def _job(job_id: str) -> Job | None:
    with next(get_session()) as session:
        return session.get(Job, job_id)


def _blog(job_id: str) -> Blog | None:
    with next(get_session()) as session:
        return session.exec(select(Blog).where(Blog.job_id == job_id)).first()


def _credits(user_id: int) -> int:
    with next(get_session()) as session:
        return session.get(User, user_id).credits_left


def _make_job(user: User, topic: str = "Durable jobs"):
    with next(get_session()) as session:
        job, created = job_service.create_job(
            session,
            user=user,
            topic=topic,
            tone="Professional",
        )
        assert created
        return job.job_id


def test_durable_generate_returns_202_and_is_idempotent(client, monkeypatch) -> None:
    user = create_user(credits_left=3)
    calls: list[str] = []

    async def fake_enqueue(job_id, attempt=0, defer_seconds=None):
        calls.append(job_id)
        return True

    monkeypatch.setattr(api_module.settings, "use_durable_jobs", True)
    monkeypatch.setattr(
        api_module.runtime,
        "get_container",
        lambda: SimpleNamespace(
            queue=SimpleNamespace(enqueue_generation=fake_enqueue),
            events=InMemoryEventBus(),
        ),
    )
    headers = {**auth_headers(user), "Idempotency-Key": "durable-request-1"}

    first = client.post(
        "/api/v1/generate",
        headers=headers,
        json={"topic": "Durable jobs", "tone": "Technical"},
    )
    assert first.status_code == 202
    job_id = first.json()["job_id"]
    assert _job(job_id).status == "queued"
    assert _blog(job_id).status == "queued"
    assert _credits(user.id) == 2
    assert job_id not in api_module.running_tasks

    second = client.post(
        "/api/v1/generate",
        headers=headers,
        json={"topic": "Durable jobs", "tone": "Technical"},
    )
    assert second.status_code == 202
    assert second.json()["job_id"] == job_id
    assert _credits(user.id) == 2
    with next(get_session()) as session:
        assert (
            len(
                session.exec(
                    select(Job).where(Job.user_id == user.id)
                ).all()
            )
            == 1
        )
    assert calls


def test_durable_cancel_refunds_once(client, monkeypatch) -> None:
    user = create_user(credits_left=3)

    async def fake_enqueue(job_id, attempt=0, defer_seconds=None):
        return True

    monkeypatch.setattr(api_module.settings, "use_durable_jobs", True)
    monkeypatch.setattr(
        api_module.runtime,
        "get_container",
        lambda: SimpleNamespace(
            queue=SimpleNamespace(enqueue_generation=fake_enqueue),
            events=InMemoryEventBus(),
        ),
    )
    created = client.post(
        "/api/v1/generate",
        headers={**auth_headers(user), "Idempotency-Key": "cancel-me"},
        json={"topic": "Cancel me"},
    )
    job_id = created.json()["job_id"]
    assert _credits(user.id) == 2

    first = client.post(
        f"/api/v1/cancel/{job_id}",
        headers=auth_headers(user),
    )
    second = client.post(
        f"/api/v1/cancel/{job_id}",
        headers=auth_headers(user),
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert _job(job_id).status == "cancelled"
    assert _blog(job_id).status == "abandoned"
    assert _credits(user.id) == 3


def test_admin_can_list_jobs(client) -> None:
    admin = create_user(is_admin=True)
    user = create_user(credits_left=3)
    job_id = _make_job(user)

    response = client.get(
        "/api/v1/admin/jobs",
        headers=auth_headers(admin),
    )

    assert response.status_code == 200
    assert any(item["job_id"] == job_id for item in response.json())


def test_jobs_alias_and_queue_failure(client, monkeypatch) -> None:
    user = create_user(credits_left=3)

    async def unavailable(job_id, attempt=0, defer_seconds=None):
        raise QueueUnavailable("down")

    monkeypatch.setattr(api_module.settings, "use_durable_jobs", True)
    monkeypatch.setattr(
        api_module.runtime,
        "get_container",
        lambda: SimpleNamespace(
            queue=SimpleNamespace(enqueue_generation=unavailable),
            events=InMemoryEventBus(),
        ),
    )

    response = client.post(
        "/api/v1/jobs",
        headers={**auth_headers(user), "Idempotency-Key": "queue-down"},
        json={"topic": "Queue down"},
    )

    assert response.status_code == 503
    with next(get_session()) as session:
        job = session.exec(select(Job).where(Job.user_id == user.id)).first()
    assert job is not None
    assert job.status == "queued"
    assert _credits(user.id) == 2


async def test_worker_consumes_a_job(monkeypatch) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)

    async def fake_execute(*args, **kwargs):
        return GenerationOutput(
            plan={"blog_title": "Worker Title"},
            final="# Worker Title\n\nBody.",
            seo={"meta_description": "Description", "keywords": "jobs"},
        )

    monkeypatch.setattr(
        generation_worker.generation_service,
        "execute_generation",
        fake_execute,
    )

    await generation_worker.generate_blog_job({}, job_id)

    assert _job(job_id).status == "succeeded"
    blog = _blog(job_id)
    assert blog.status == "completed"
    assert blog.title == "Worker Title"


async def test_worker_retries_then_fails(monkeypatch) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)

    async def boom(*args, **kwargs):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(
        generation_worker.generation_service,
        "execute_generation",
        boom,
    )

    with pytest.raises(Retry):
        await generation_worker.generate_blog_job({}, job_id)
    retried = _job(job_id)
    assert retried.status == "queued"
    assert "model unavailable" in (retried.error or "")

    with next(get_session()) as session:
        stored = session.get(Job, job_id)
        stored.attempts = stored.max_attempts - 1
        session.add(stored)
        session.commit()

    await generation_worker.generate_blog_job({}, job_id)
    failed = _job(job_id)
    assert failed.status == "failed"
    assert "model unavailable" in (failed.error or "")


async def test_worker_cancellation_refunds_once(monkeypatch) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)
    assert _credits(user.id) == 2

    async def cancelled(*args, **kwargs):
        raise generation_service.GenerationCancelled()

    monkeypatch.setattr(
        generation_worker.generation_service,
        "execute_generation",
        cancelled,
    )

    await generation_worker.generate_blog_job({}, job_id)
    assert _job(job_id).status == "cancelled"
    assert _blog(job_id).status == "abandoned"
    assert _credits(user.id) == 3

    await generation_worker.generate_blog_job({}, job_id)
    assert _credits(user.id) == 3


async def test_worker_shutdown_requeues(monkeypatch) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)

    async def shutdown(*args, **kwargs):
        raise asyncio.CancelledError()

    monkeypatch.setattr(
        generation_worker.generation_service,
        "execute_generation",
        shutdown,
    )

    with pytest.raises(asyncio.CancelledError):
        await generation_worker.generate_blog_job({}, job_id)

    requeued = _job(job_id)
    assert requeued.status == "queued"
    assert _blog(job_id).status == "queued"


async def test_reaper_requeues_stale_job(monkeypatch) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)
    with next(get_session()) as session:
        job_service.mark_running(session, job_id, "dead-worker")
        job = session.get(Job, job_id)
        job.heartbeat_at = datetime.utcnow() - timedelta(minutes=10)
        job.locked_at = job.heartbeat_at
        job.timeout_at = datetime.utcnow() + timedelta(minutes=10)
        session.add(job)
        session.commit()

    enqueued: list[tuple[str, int, float | None]] = []

    async def fake_enqueue(job_id, defer_seconds=None):
        enqueued.append((job_id, defer_seconds))
        return True

    monkeypatch.setattr(
        reaper,
        "get_container",
        lambda: SimpleNamespace(
            queue=SimpleNamespace(enqueue_recovery=fake_enqueue),
            events=InMemoryEventBus(),
        ),
    )

    actions = await reaper.reap_once()

    assert any(action.job_id == job_id for action in actions)
    assert _job(job_id).status == "queued"
    assert _blog(job_id).status == "queued"
    assert enqueued


async def test_reaper_times_out_stuck_job(monkeypatch) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)
    with next(get_session()) as session:
        job_service.mark_running(session, job_id, "stuck-worker")
        job = session.get(Job, job_id)
        job.timeout_at = datetime.utcnow() - timedelta(seconds=1)
        job.heartbeat_at = datetime.utcnow()
        session.add(job)
        session.commit()

    async def fake_enqueue(*args, **kwargs):
        return True

    monkeypatch.setattr(
        reaper,
        "get_container",
        lambda: SimpleNamespace(
            queue=SimpleNamespace(enqueue_recovery=fake_enqueue),
            events=InMemoryEventBus(),
        ),
    )

    await reaper.reap_once()

    assert _job(job_id).status == "timed_out"
    assert _blog(job_id).status == "failed"


async def test_reaper_fails_after_max_attempts(monkeypatch) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)
    with next(get_session()) as session:
        stored = session.get(Job, job_id)
        stored.max_attempts = 1
        session.add(stored)
        session.commit()
        job_service.mark_running(session, job_id, "dead-worker")
        job = session.get(Job, job_id)
        job.heartbeat_at = datetime.utcnow() - timedelta(minutes=10)
        job.timeout_at = datetime.utcnow() + timedelta(minutes=10)
        session.add(job)
        session.commit()

    async def fake_enqueue(*args, **kwargs):
        return True

    monkeypatch.setattr(
        reaper,
        "get_container",
        lambda: SimpleNamespace(
            queue=SimpleNamespace(enqueue_recovery=fake_enqueue),
            events=InMemoryEventBus(),
        ),
    )

    await reaper.reap_once()

    assert _job(job_id).status == "failed"
    assert _blog(job_id).status == "failed"


async def test_reaper_recovers_a_lost_queued_job(monkeypatch) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)
    with next(get_session()) as session:
        job = session.get(Job, job_id)
        job.updated_at = datetime.utcnow() - timedelta(minutes=5)
        job.next_retry_at = None
        session.add(job)
        session.commit()

    enqueued: list[str] = []

    async def fake_enqueue(job_id, defer_seconds=None):
        enqueued.append(job_id)
        return True

    monkeypatch.setattr(
        reaper,
        "get_container",
        lambda: SimpleNamespace(
            queue=SimpleNamespace(enqueue_recovery=fake_enqueue),
            events=InMemoryEventBus(),
        ),
    )

    actions = await reaper.reap_once()

    assert any(action.reason == "queued_recovery" for action in actions)
    assert job_id in enqueued
