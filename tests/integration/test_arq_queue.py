import os
from uuid import uuid4

import pytest

from app.database import get_session
from app.schemas.db_models import Job
from app.services import job_service
from app.services.generation_service import GenerationOutput
from tests.helpers import create_user
from workers import generation_worker

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_REDIS_URL"),
    reason="TEST_REDIS_URL is not configured",
)


async def ping(_ctx, value: str) -> str:
    return value


async def test_generation_worker_consumes_a_real_queue_job(monkeypatch) -> None:
    from arq import create_pool
    from arq.connections import RedisSettings
    from arq.worker import Worker

    url = os.environ["TEST_REDIS_URL"]
    queue_name = f"test-{uuid4().hex}"
    pool = await create_pool(
        RedisSettings.from_dsn(url),
        default_queue_name=queue_name,
    )
    await pool.flushdb()

    user = create_user(credits_left=3)
    with next(get_session()) as session:
        job, _ = job_service.create_job(
            session,
            user=user,
            topic="Real Arq job",
            tone="Professional",
        )

    async def fake_execute(*args, **kwargs):
        return GenerationOutput(
            plan={"blog_title": "Real Arq Title"},
            final="# Real Arq Title\n\nBody.",
        )

    monkeypatch.setattr(
        generation_worker.generation_service,
        "execute_generation",
        fake_execute,
    )

    queued = await pool.enqueue_job("generate_blog_job", job.job_id)
    assert queued is not None
    worker = Worker(
        functions=[generation_worker.generate_blog_job],
        queue_name=queue_name,
        redis_pool=pool,
        burst=True,
        max_burst_jobs=1,
        handle_signals=False,
        job_timeout=30,
        max_tries=3,
    )
    try:
        await worker.async_run()
        with next(get_session()) as session:
            stored = session.get(Job, job.job_id)
        assert stored.status == "succeeded"
    finally:
        await pool.aclose()


async def test_arq_enqueues_and_a_worker_consumes() -> None:
    from arq import create_pool
    from arq.connections import RedisSettings
    from arq.jobs import Job
    from arq.worker import Worker

    url = os.environ["TEST_REDIS_URL"]
    queue_name = f"test-{uuid4().hex}"
    pool = await create_pool(
        RedisSettings.from_dsn(url),
        default_queue_name=queue_name,
    )
    await pool.flushdb()

    job = await pool.enqueue_job("ping", "ok")
    assert job is not None

    worker = Worker(
        functions=[ping],
        queue_name=queue_name,
        redis_pool=pool,
        burst=True,
        max_burst_jobs=1,
        handle_signals=False,
        job_timeout=10,
    )
    try:
        await worker.async_run()
        result = await Job(job.job_id, pool, _queue_name=queue_name).result(
            timeout=5
        )
        assert result == "ok"
    finally:
        await pool.aclose()
