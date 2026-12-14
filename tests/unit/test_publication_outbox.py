import hashlib
from uuid import uuid4

import pytest
from sqlmodel import select

from app.application.errors import PermissionDenied
from app.application.use_cases.publish_post import PublishPost
from app.container import build_container
from app.database import get_session
from app.ports.publishers import PublisherError, PublisherRegistry
from app.ports.storage import StoredObject
from app.schemas.db_models import Blog, Publication
from app.services import storage_service
from app.services.credential_service import ResolvedCredential
from app.services.publishing_content import prepare_content
from app.settings import get_settings
from tests.fakes import FakePublisher, InMemoryQueue
from tests.helpers import create_user


class FlakyPublisher(FakePublisher):
    def __init__(self, failures: int = 1, status_code: int = 500):
        super().__init__()
        self.failures = failures
        self.status_code = status_code

    async def publish(self, request):
        self.requests.append(request)
        if self.failures:
            self.failures -= 1
            raise PublisherError("temporary", status_code=self.status_code)
        return self.url


class RefreshPublisher(FlakyPublisher):
    async def refresh(self, request):
        from app.ports.publishers import RefreshedCredential

        return RefreshedCredential(secret="refreshed", refresh_token="new-refresh")


def _blog(user) -> Blog:
    with next(get_session()) as session:
        blog = Blog(
            job_id=f"job-publish-{uuid4().hex}",
            user_id=user.id,
            topic="Publishing",
            title="Publishing",
            status="completed",
        )
        session.add(blog)
        session.commit()
        session.refresh(blog)
        return blog


def _credential() -> ResolvedCredential:
    return ResolvedCredential(
        id=1,
        provider="devto",
        secret="secret",
        config={},
    )


@pytest.mark.asyncio
async def test_publish_is_idempotent_and_records_a_publication() -> None:
    user = create_user()
    blog = _blog(user)
    publisher = FakePublisher()
    queue = InMemoryQueue()

    with next(get_session()) as session:
        use_case = PublishPost(
            session,
            PublisherRegistry({"devto": publisher}),
            credential=_credential(),
            user_id=user.id,
            queue=queue,
        )
        first = await use_case.execute("devto", blog, "body")
        second = await use_case.execute("devto", blog, "body")
        assert first.url == publisher.url
        assert second.url == publisher.url
        assert len(publisher.requests) == 1
    with next(get_session()) as session:
        publications = session.exec(
            select(Publication).where(Publication.job_id == blog.job_id)
        ).all()
    assert len(publications) == 1
    assert publications[0].status == "published"
    assert publications[0].external_url == publisher.url


@pytest.mark.asyncio
async def test_publish_rejects_non_owner() -> None:
    owner = create_user()
    other = create_user()
    blog = _blog(owner)
    with next(get_session()) as session:
        use_case = PublishPost(
            session,
            PublisherRegistry({"devto": FakePublisher()}),
            credential=_credential(),
            user_id=other.id,
        )
        with pytest.raises(PermissionDenied):
            await use_case.execute("devto", blog, "body")


@pytest.mark.asyncio
async def test_publish_failure_schedules_a_retry() -> None:
    user = create_user()
    blog = _blog(user)
    publisher = FlakyPublisher()
    queue = InMemoryQueue()
    settings = get_settings()
    old_attempts = settings.publish_max_attempts
    settings.publish_max_attempts = 3
    try:
        with next(get_session()) as session:
            use_case = PublishPost(
                session,
                PublisherRegistry({"devto": publisher}),
                credential=_credential(),
                user_id=user.id,
                queue=queue,
            )
            with pytest.raises(PublisherError):
                await use_case.execute("devto", blog, "body")
        with next(get_session()) as session:
            publication = session.exec(
                select(Publication).where(Publication.job_id == blog.job_id)
            ).one()
        assert publication.status == "retrying"
        assert publication.attempts == 1
        assert queue.published
    finally:
        settings.publish_max_attempts = old_attempts


@pytest.mark.asyncio
async def test_publication_token_refresh_is_persisted() -> None:
    build_container()
    user = create_user()
    blog = _blog(user)
    publisher = RefreshPublisher(failures=1, status_code=401)
    with next(get_session()) as session:
        use_case = PublishPost(
            session,
            PublisherRegistry({"devto": publisher}),
            credential=ResolvedCredential(
                id=1,
                provider="devto",
                secret="expired",
                refresh_token="refresh",
                config={},
            ),
            user_id=user.id,
        )
        result = await use_case.execute("devto", blog, "body")
    assert result.url == publisher.url
    assert len(publisher.requests) == 2


def test_cdn_asset_urls_are_rehosted_and_marked_public(monkeypatch) -> None:
    class CDNStorage:
        def put(self, key, data, content_type):
            return StoredObject(
                key=key,
                size=len(data),
                checksum=hashlib.sha256(data).hexdigest(),
                content_type=content_type,
            )

        def get(self, key):
            return b"png"

        def delete(self, key):
            return None

        def exists(self, key):
            return True

        def signed_url(self, key, expires_seconds):
            return None

        def public_url(self, key):
            return f"https://cdn.example/{key}"

        def list_keys(self, prefix=""):
            return []

    user = create_user()
    blog = _blog(user)
    storage_service.set_adapter(CDNStorage())
    with next(get_session()) as session:
        storage_service.write_image_bytes(
            user.id or 0,
            blog.job_id,
            "one.png",
            b"png",
        )
        content = prepare_content(
            "![x](/api/v1/assets/%s/one.png)" % blog.job_id,
            blog,
            session,
        )
        session.commit()
    assert content == "![x](https://cdn.example/images/%s/%s/one.png)" % (
        user.id,
        blog.job_id,
    )
    from app.services import asset_service

    with next(get_session()) as session:
        asset = asset_service.get_asset(session, blog.job_id, "one.png")
    assert asset is not None
    assert asset.visibility == "public"


@pytest.mark.asyncio
async def test_scheduled_publish_is_queued_without_posting() -> None:
    from datetime import timedelta

    from app.utils.time import utcnow

    user = create_user()
    blog = _blog(user)
    publisher = FakePublisher()
    queue = InMemoryQueue()
    with next(get_session()) as session:
        result = await PublishPost(
            session,
            PublisherRegistry({"devto": publisher}),
            credential=_credential(),
            user_id=user.id,
            queue=queue,
        ).execute(
            "devto",
            blog,
            "body",
            scheduled_at=utcnow() + timedelta(hours=1),
        )
    assert result.status == "scheduled"
    assert publisher.requests == []
    assert queue.published


def test_claim_is_exclusive_and_respects_backoff() -> None:
    from datetime import timedelta

    from app.repositories.publications import PublicationRepository
    from app.utils.time import utcnow

    user = create_user()
    blog = _blog(user)
    with next(get_session()) as session:
        publication = Publication(
            user_id=user.id,
            blog_id=blog.id or 0,
            job_id=blog.job_id,
            platform="devto",
            status="pending",
            idempotency_key=f"claim:{uuid4().hex}",
            content_version="v1",
            next_attempt_at=utcnow(),
        )
        session.add(publication)
        session.commit()
        session.refresh(publication)
        repository = PublicationRepository(session)
        assert repository.claim(publication.id or 0, locked_by="one") is True
        assert repository.claim(publication.id or 0, locked_by="two") is False

        publication = repository.get(publication.id or 0)
        assert publication is not None
        publication.status = "retrying"
        publication.locked_at = None
        publication.next_attempt_at = utcnow() + timedelta(minutes=5)
        session.add(publication)
        session.commit()

        assert repository.claim(publication.id or 0, locked_by="three") is False

        publication.next_attempt_at = utcnow() - timedelta(seconds=1)
        session.add(publication)
        session.commit()
        assert repository.claim(publication.id or 0, locked_by="four") is True


@pytest.mark.asyncio
async def test_repeat_publish_while_retrying_does_not_post_again() -> None:
    user = create_user()
    blog = _blog(user)
    publisher = FlakyPublisher()
    queue = InMemoryQueue()
    settings = get_settings()
    old_attempts = settings.publish_max_attempts
    settings.publish_max_attempts = 3
    try:
        with next(get_session()) as session:
            use_case = PublishPost(
                session,
                PublisherRegistry({"devto": publisher}),
                credential=_credential(),
                user_id=user.id,
                queue=queue,
            )
            with pytest.raises(PublisherError):
                await use_case.execute("devto", blog, "body")
            result = await use_case.execute("devto", blog, "body")
        assert result.status == "retrying"
        assert result.url is None
        assert len(publisher.requests) == 1
    finally:
        settings.publish_max_attempts = old_attempts


def test_retry_backoff_is_exponential_and_capped() -> None:
    from app.domain.publishing import retry_delay

    assert retry_delay(1, 30, 3600) == 30
    assert retry_delay(2, 30, 3600) == 60
    assert retry_delay(20, 30, 3600) == 3600


@pytest.mark.asyncio
async def test_invalid_publisher_url_is_rejected() -> None:
    class BadUrlPublisher(FakePublisher):
        async def publish(self, request):
            self.requests.append(request)
            return "javascript:alert(1)"

    user = create_user()
    blog = _blog(user)
    publisher = BadUrlPublisher()
    with next(get_session()) as session:
        use_case = PublishPost(
            session,
            PublisherRegistry({"devto": publisher}),
            credential=_credential(),
            user_id=user.id,
        )
        with pytest.raises(PublisherError):
            await use_case.execute("devto", blog, "body")
    with next(get_session()) as session:
        publication = session.exec(
            select(Publication).where(Publication.job_id == blog.job_id)
        ).one()
    assert publication.status == "retrying"
    assert publication.external_url is None
