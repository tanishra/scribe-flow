from uuid import uuid4

import pytest
from sqlmodel import select

from app.application.use_cases.publish_post import PublishPost
from app.container import build_container, set_container
from app.database import get_session
from app.ports.publishers import PublisherRegistry
from app.schemas.db_models import Blog, Publication
from app.services import credential_service, storage_service
from app.services.credential_service import ResolvedCredential
from app.settings import get_settings
from app.utils.time import utcnow
from tests.fakes import FakePublisher, InMemoryQueue
from tests.helpers import auth_headers, create_user
from workers.publishing_worker import publish_publication_job


@pytest.mark.asyncio
async def test_outbox_worker_publishes_and_updates_the_blog(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    container = build_container()
    container.publishers = PublisherRegistry({"devto": FakePublisher()})
    container.queue = InMemoryQueue()
    set_container(container)

    settings = get_settings()
    monkeypatch.setattr(settings, "publish_async", True)
    monkeypatch.setattr(settings, "publish_max_attempts", 3)

    user = create_user()
    job_id = "job-outbox-worker"
    storage_service.write_blog(user.id or 0, job_id, "# Outbox\n\nBody.")
    with next(get_session()) as session:
        blog = Blog(
            job_id=job_id,
            user_id=user.id,
            topic="Outbox",
            title="Outbox",
            status="completed",
        )
        session.add(blog)
        session.commit()
        session.refresh(blog)
        credential_service.set_credential(
            session,
            user_id=user.id or 0,
            provider="devto",
            secret="secret",
        )
        use_case = PublishPost(
            session,
            container.publishers,
            credential=ResolvedCredential(
                id=1,
                provider="devto",
                secret="secret",
            ),
            user_id=user.id,
            queue=container.queue,
        )
        result = await use_case.execute("devto", blog, "# Outbox\n\nBody.")
        assert result.status == "pending"
        publication = session.exec(
            select(Publication).where(Publication.job_id == job_id)
        ).one()
        assert publication.status == "pending"
        assert container.queue.published

    await publish_publication_job({}, publication.id or 0)

    with next(get_session()) as session:
        stored = session.get(Publication, publication.id)
        stored_blog = session.exec(
            select(Blog).where(Blog.job_id == job_id)
        ).one()
    assert stored is not None
    assert stored.status == "published"
    assert stored.external_url == container.publishers.get("devto").url
    assert stored_blog.devto_url == stored.external_url


def test_status_and_retry_endpoints(client, monkeypatch) -> None:
    from types import SimpleNamespace

    from app.routers.publishing import status as status_router

    user = create_user()
    job_id = f"job-status-{uuid4().hex}"
    with next(get_session()) as session:
        blog = Blog(
            job_id=job_id,
            user_id=user.id,
            topic="Status",
            title="Status",
            status="completed",
        )
        session.add(blog)
        session.commit()
        session.refresh(blog)
        publication = Publication(
            user_id=user.id,
            blog_id=blog.id,
            job_id=job_id,
            platform="devto",
            status="dead_letter",
            idempotency_key=f"status:{uuid4().hex}",
            content_version="v1",
            attempts=5,
            max_attempts=5,
            last_error="failed",
        )
        session.add(publication)
        session.commit()
        session.refresh(publication)
        publication_id = publication.id

    statuses = client.get(
        f"/api/v1/publish/status/{job_id}",
        headers=auth_headers(user),
    )
    assert statuses.status_code == 200
    assert statuses.json()[0]["status"] == "dead_letter"

    queue = InMemoryQueue()
    monkeypatch.setattr(
        status_router,
        "get_container",
        lambda: SimpleNamespace(queue=queue),
    )
    retry = client.post(
        f"/api/v1/publish/publications/{publication_id}/retry",
        headers=auth_headers(user),
    )
    assert retry.status_code == 200
    assert retry.json()["status"] == "pending"
    assert queue.published


@pytest.mark.asyncio
async def test_scheduled_cron_enqueues_due_and_stale_publications() -> None:
    from datetime import timedelta

    from workers.publishing_worker import publish_scheduled_job

    container = build_container()
    container.queue = InMemoryQueue()
    set_container(container)

    user = create_user()
    now = utcnow()
    with next(get_session()) as session:
        due = Publication(
            user_id=user.id,
            blog_id=1,
            job_id=f"due-{uuid4().hex}",
            platform="devto",
            status="scheduled",
            idempotency_key=f"due:{uuid4().hex}",
            content_version="v1",
            next_attempt_at=now - timedelta(seconds=5),
            scheduled_at=now - timedelta(seconds=5),
        )
        stale = Publication(
            user_id=user.id,
            blog_id=1,
            job_id=f"stale-{uuid4().hex}",
            platform="devto",
            status="publishing",
            idempotency_key=f"stale:{uuid4().hex}",
            content_version="v1",
            next_attempt_at=now - timedelta(minutes=30),
            locked_at=now - timedelta(minutes=30),
            locked_by="crashed-worker",
        )
        fresh = Publication(
            user_id=user.id,
            blog_id=1,
            job_id=f"fresh-{uuid4().hex}",
            platform="devto",
            status="publishing",
            idempotency_key=f"fresh:{uuid4().hex}",
            content_version="v1",
            next_attempt_at=now,
            locked_at=now,
            locked_by="live-worker",
        )
        session.add_all([due, stale, fresh])
        session.commit()
        due_id = due.id
        stale_id = stale.id
        fresh_id = fresh.id

    count = await publish_scheduled_job({})

    enqueued = {publication_id for publication_id, _ in container.queue.published}
    assert count >= 2
    assert due_id in enqueued
    assert stale_id in enqueued
    assert fresh_id not in enqueued
    assert all(
        suffix.startswith("due:")
        for suffix in container.queue.publication_suffixes
    )


@pytest.mark.asyncio
async def test_linkedin_refresh_job_updates_expiring_tokens(monkeypatch) -> None:
    from datetime import timedelta

    import workers.publishing_worker as publishing_worker
    from app.ports.publishers import RefreshedCredential
    from app.services.credential_service import ResolvedCredential
    from app.utils.time import utcnow

    class RefreshingLinkedIn:
        async def refresh(self, request):
            assert request.refresh_token == "old-refresh"
            return RefreshedCredential(
                secret="new-access",
                refresh_token="new-refresh",
                expires_at=utcnow() + timedelta(days=60),
            )

    container = build_container()
    container.publishers = PublisherRegistry(
        {"linkedin": RefreshingLinkedIn()}
    )
    set_container(container)

    monkeypatch.setattr(publishing_worker.settings, "linkedin_client_id", "client")
    monkeypatch.setattr(
        publishing_worker.settings,
        "linkedin_client_secret",
        "secret",
    )

    user = create_user()
    with next(get_session()) as session:
        credential_service.set_credential(
            session,
            user_id=user.id or 0,
            provider="linkedin",
            secret="old-access",
            config={"urn": "urn:li:person:1"},
            refresh_token="old-refresh",
            expires_at=utcnow() + timedelta(hours=1),
        )

    refreshed = await publishing_worker.refresh_linkedin_tokens_job({})
    assert refreshed == 1

    with next(get_session()) as session:
        resolved = credential_service.resolve(
            session,
            user_id=user.id or 0,
            provider="linkedin",
            actor_id=user.id or 0,
        )
    assert isinstance(resolved, ResolvedCredential)
    assert resolved.secret == "new-access"
    assert resolved.refresh_token == "new-refresh"


def test_retry_rejects_a_live_publishing_attempt(client) -> None:
    user = create_user()
    job_id = f"job-live-{uuid4().hex}"
    with next(get_session()) as session:
        blog = Blog(
            job_id=job_id,
            user_id=user.id,
            topic="Live",
            title="Live",
            status="completed",
        )
        session.add(blog)
        session.commit()
        session.refresh(blog)
        publication = Publication(
            user_id=user.id,
            blog_id=blog.id,
            job_id=job_id,
            platform="devto",
            status="publishing",
            idempotency_key=f"live:{uuid4().hex}",
            content_version="v1",
            attempts=1,
            max_attempts=5,
            locked_at=utcnow(),
            locked_by="worker",
        )
        session.add(publication)
        session.commit()
        session.refresh(publication)
        publication_id = publication.id

    response = client.post(
        f"/api/v1/publish/publications/{publication_id}/retry",
        headers=auth_headers(user),
    )
    assert response.status_code == 409
