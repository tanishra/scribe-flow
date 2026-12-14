"""End-to-end API flow with real storage, DB, worker, and faked providers.

Covers the full portfolio flow:
Google sign-in -> create job -> worker generation with the real graph ->
events/status -> edit -> share/public render -> publish (idempotent) ->
payment verification -> credit/payment reconciliation.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlmodel import select

from app.container import build_container, set_container
from app.database import get_session
from app.ports.publishers import PublisherRegistry
from app.routers import auth as auth_router
from app.schemas.db_models import Blog, Job, Publication, User
from app.schemas.models import (
    ImageDecisionList,
    Plan,
    RouterDecision,
    SEOData,
    Task,
)
from app.services import (
    credential_service,
    payment_service,
    storage_service,
)
from app.services.credit_service import reconcile_credits
from app.services.moderation_service import ModerationService
from app.settings import get_settings
from tests.fakes import (
    FakeGateway,
    FakeImageGenerator,
    FakeLLM,
    FakePublisher,
    FakeSearch,
    InMemoryQueue,
    SequentialIds,
)
from workers.generation_worker import generate_blog_job

ARTICLE = (
    "## Why durable content pipelines matter\n\n"
    "A durable content pipeline survives worker restarts because every job is "
    "stored in Postgres before a worker starts. Idempotency keys prevent "
    "duplicate charges when users retry a request. A credit ledger makes every "
    "hold, capture, grant, and refund auditable. Structured events let any API "
    "worker replay progress over SSE, and trace propagation connects the API, "
    "queue, and worker into one diagnostic timeline. The result is a content "
    "workflow that is reliable enough to operate rather than merely demo."
)


def _fake_container(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    monkeypatch.setattr(storage_service, "PROFILE_ROOT", tmp_path / "profiles")
    storage_service.ensure_dirs()

    plan = Plan(
        blog_title="Durable Content Pipelines",
        reasoning="One tightly scoped section for the end-to-end fixture.",
        audience="engineers",
        tone="Technical",
        tasks=[
            Task(
                id=1,
                title="Why durable content pipelines matter",
                section_type="introduction",
                goal="Explain durability, idempotency, and observability.",
                bullets=[
                    "durable jobs",
                    "idempotency",
                    "observability",
                ],
                target_words=120,
            )
        ],
    )
    llm = FakeLLM(
        responses=[ARTICLE] * 12,
        structured={
            RouterDecision: RouterDecision(
                reasoning="Closed-book portfolio fixture.",
                needs_research=False,
                mode="closed_book",
                queries=[],
            ),
            Plan: plan,
            ImageDecisionList: ImageDecisionList(decisions=[]),
            SEOData: SEOData(
                meta_description="A durable, observable content pipeline.",
                keywords="durability, idempotency, observability",
                slug="durable-content-pipelines",
            ),
        },
    )
    publisher = FakePublisher("https://dev.to/authograph/durable-pipelines")
    gateway = FakeGateway()

    container = build_container()
    container.llm = llm
    container.search = FakeSearch()
    container.image_generator = FakeImageGenerator()
    container.ids = SequentialIds("img")
    container.queue = InMemoryQueue()
    container.publishers = PublisherRegistry({"devto": publisher})
    container.moderation = ModerationService(None)
    container.payments = gateway
    payment_service.gateway = gateway
    set_container(container)

    settings = get_settings()
    monkeypatch.setattr(settings, "use_durable_jobs", True)
    monkeypatch.setattr(settings, "publish_async", False)
    monkeypatch.setattr(settings, "enable_url_liveness_check", False)
    return container, publisher, gateway


@pytest.mark.asyncio
async def test_full_portfolio_flow(client, monkeypatch, tmp_path) -> None:
    container, publisher, gateway = _fake_container(tmp_path, monkeypatch)

    async def fake_google(token: str):
        assert token == "e2e-google-token"
        return {
            "sub": f"google-{uuid4().hex}",
            "email": f"e2e-{uuid4().hex}@example.com",
            "email_verified": True,
            "name": "E2E Author",
            "iss": "accounts.google.com",
        }

    monkeypatch.setattr(auth_router, "verify_google_token", fake_google)

    login = client.post(
        "/api/v1/auth/google-login",
        json={"token": "e2e-google-token"},
    )
    assert login.status_code == 200
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    user_id = me.json()["id"]
    assert me.json()["credits_left"] == 3

    created = client.post(
        "/api/v1/generate",
        headers={"Idempotency-Key": f"e2e-{uuid4().hex}"},
        json={"topic": "Durable content pipelines", "tone": "Technical"},
    )
    assert created.status_code == 202
    job_id = created.json()["job_id"]
    assert any(item[0] == job_id for item in container.queue.enqueued)

    await generate_blog_job({}, job_id)

    with next(get_session()) as session:
        job = session.get(Job, job_id)
        blog = session.exec(select(Blog).where(Blog.job_id == job_id)).one()
        assert job is not None
        assert job.status == "succeeded"
        assert blog.status == "completed"
        assert blog.slug == "durable-content-pipelines"
        assert blog.quality_json

    events = client.get(f"/api/v1/jobs/{job_id}/events")
    assert events.status_code == 200
    event_types = [event["type"] for event in events.json()]
    assert "job_completed" in event_types
    assert "seo_ready" in event_types

    content = client.get(f"/api/v1/blogs/{job_id}/content")
    assert content.status_code == 200
    assert "durable content pipeline" in content.text.lower()

    edited = client.patch(
        f"/api/v1/blogs/{job_id}",
        json={"content": ARTICLE + "\n\nEdited in the portfolio flow."},
    )
    assert edited.status_code == 200
    assert "Edited in the portfolio flow." in client.get(
        f"/api/v1/blogs/{job_id}/content"
    ).text

    shared = client.post(f"/api/v1/blogs/{job_id}/share")
    assert shared.status_code == 200
    assert shared.json()["is_public"] is True
    public_html = client.get(f"/api/v1/public/render/{job_id}")
    assert public_html.status_code == 200
    assert "Edited in the portfolio flow." in public_html.text

    with next(get_session()) as session:
        credential_service.set_credential(
            session,
            user_id=user_id,
            provider="devto",
            secret="devto-e2e-secret",
            actor_id=user_id,
        )

    first_publish = client.post(f"/api/v1/publish/devto/{job_id}")
    assert first_publish.status_code == 200
    assert first_publish.json()["url"] == publisher.url
    second_publish = client.post(f"/api/v1/publish/devto/{job_id}")
    assert second_publish.status_code == 200
    assert second_publish.json()["url"] == publisher.url
    assert len(publisher.requests) == 1

    status = client.get(f"/api/v1/publish/status/{job_id}")
    assert status.status_code == 200
    assert status.json()[0]["status"] == "published"

    order_resp = client.post(
        "/api/v1/payment/create-order",
        json={"plan": "basic"},
    )
    assert order_resp.status_code == 200
    order_id = order_resp.json()["order_id"]
    payment_id = gateway.mark_captured(order_id)

    verified = client.post(
        "/api/v1/payment/verify",
        json={
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": "valid-signature",
        },
    )
    assert verified.status_code == 200
    assert verified.json()["credits_added"] == 20
    replay = client.post(
        "/api/v1/payment/verify",
        json={
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": "valid-signature",
        },
    )
    assert replay.status_code == 200
    assert replay.json()["already_processed"] is True

    with next(get_session()) as session:
        user = session.get(User, user_id)
        assert user is not None
        assert user.credits_left == 22
        mismatches = reconcile_credits(session) + payment_service.reconcile_payments(
            session
        )
        relevant = [
            item
            for item in mismatches
            if item.get("user_id") == user_id
            or item.get("job_id") == job_id
            or item.get("order_id") == order_id
            or item.get("payment_id") == payment_id
        ]
        assert relevant == []
        publication = session.exec(
            select(Publication).where(Publication.job_id == job_id)
        ).one()
        assert publication.status == "published"
