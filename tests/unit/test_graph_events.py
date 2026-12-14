import pytest

from app.container import build_container
from app.schemas.models import (
    ImageDecisionList,
    Plan,
    RouterDecision,
    SEOData,
    Task,
)
from app.services import generation_service, storage_service
from tests.fakes import (
    FakeImageGenerator,
    FakeLLM,
    FakeSearch,
    InMemoryEventBus,
    SequentialIds,
)


@pytest.mark.asyncio
async def test_graph_emits_explicit_domain_events(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    plan = Plan(
        blog_title="Events",
        reasoning="One section.",
        audience="engineers",
        tone="Technical",
        tasks=[
            Task(
                id=1,
                title="Events",
                goal="Emit events.",
                bullets=["one", "two", "three"],
                target_words=120,
            )
        ],
    )
    container = build_container()
    container.llm = FakeLLM(
        responses=["## Events\n\nDomain events."],
        structured={
            RouterDecision: RouterDecision(
                reasoning="No research.",
                needs_research=False,
                mode="closed_book",
            ),
            Plan: plan,
            ImageDecisionList: ImageDecisionList(decisions=[]),
            SEOData: SEOData(meta_description="meta", keywords="events"),
        },
    )
    container.search = FakeSearch()
    container.image_generator = FakeImageGenerator()
    container.ids = SequentialIds()
    container.events = InMemoryEventBus()

    await generation_service.execute_generation(
        "job-events",
        "Events",
        "Technical",
        1,
        container=container,
    )

    event_types = {event[1] for event in container.events.events}
    assert {
        "stage_started",
        "plan_created",
        "section_completed",
        "content_updated",
        "seo_ready",
    } <= event_types
    assert "job_completed" not in event_types
