"""Failure-injection checks for provider, worker, and storage faults."""

from datetime import timedelta
from uuid import uuid4

import pytest
from arq import Retry

from app.container import build_container, set_container
from app.database import get_session
from app.observability import metrics
from app.schemas.db_models import Job
from app.services import generation_service, job_service, storage_service
from app.utils.time import utcnow
from tests.fakes import InMemoryQueue
from tests.helpers import create_user


def _queue() -> InMemoryQueue:
    container = build_container()
    container.queue = InMemoryQueue()
    set_container(container)
    return container.queue


@pytest.mark.asyncio
async def test_provider_429_requeues_the_job_with_backoff(monkeypatch) -> None:
    _queue()
    user = create_user()
    with next(get_session()) as session:
        job, created = job_service.create_job(
            session,
            user=user,
            topic="Chaos",
            tone="Professional",
        )
        assert created

    async def rate_limited(*args, **kwargs):
        raise RuntimeError("429 rate limit")

    monkeypatch.setattr(
        generation_service,
        "execute_generation",
        rate_limited,
    )
    from workers.generation_worker import generate_blog_job

    with pytest.raises(Retry):
        await generate_blog_job({}, job.job_id)

    with next(get_session()) as session:
        stored = job_service.get_job(session, job.job_id)
    assert stored is not None
    assert stored.status == "queued"
    assert stored.next_retry_at is not None
    assert stored.error and "429" in stored.error


@pytest.mark.asyncio
async def test_stale_worker_job_is_reaped_and_requeued() -> None:
    queue = _queue()
    user = create_user()
    with next(get_session()) as session:
        job, _ = job_service.create_job(
            session,
            user=user,
            topic="Chaos",
            tone="Professional",
        )
        job_service.mark_running(session, job.job_id, "dead-worker")
        stored = session.get(Job, job.job_id)
        stored.heartbeat_at = utcnow() - timedelta(minutes=10)
        stored.locked_at = utcnow() - timedelta(minutes=10)
        session.add(stored)
        session.commit()
        job_id = job.job_id

    from workers.reaper import reap_once

    actions = await reap_once()

    with next(get_session()) as session:
        stored = job_service.get_job(session, job_id)
    assert any(action.job_id == job_id for action in actions)
    assert stored is not None
    assert stored.status == "queued"
    assert queue.recovered


def test_storage_error_fails_readiness_and_increments_metric(client, monkeypatch) -> None:
    class BrokenStorage:
        def exists(self, key):
            raise RuntimeError("bucket unavailable")

    from app import health

    monkeypatch.setattr(health.storage_service, "get_adapter", lambda: BrokenStorage())
    before = metrics.STORAGE_ERRORS.labels(operation="healthcheck")._value.get()

    response = client.get("/readyz")

    after = metrics.STORAGE_ERRORS.labels(operation="healthcheck")._value.get()
    assert response.status_code == 503
    assert response.json()["checks"]["storage"] == "error"
    assert after == before + 1


def test_storage_write_error_propagates_and_is_counted(monkeypatch) -> None:
    class BrokenStorage:
        def put(self, key, data, content_type):
            raise RuntimeError("disk full")

    monkeypatch.setattr(storage_service, "get_adapter", lambda: BrokenStorage())
    before = metrics.STORAGE_ERRORS.labels(operation="put_blog")._value.get()

    with pytest.raises(RuntimeError):
        storage_service.write_blog(1, f"job-{uuid4().hex}", "# body")

    after = metrics.STORAGE_ERRORS.labels(operation="put_blog")._value.get()
    assert after == before + 1


def test_database_outage_fails_readiness(client) -> None:
    from app.api import app
    from app.database import get_session

    class BrokenSession:
        def connection(self):
            raise RuntimeError("database restarted")

    app.dependency_overrides[get_session] = lambda: BrokenSession()
    try:
        response = client.get("/readyz")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "error"
