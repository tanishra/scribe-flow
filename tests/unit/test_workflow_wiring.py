import pytest

from app.container import build_container
from app.main import run_workflow
from app.schemas.models import (
    ImageDecisionList,
    Plan,
    RouterDecision,
    SEOData,
    Task,
)
from app.services import storage_service
from tests.fakes import (
    FakeImageGenerator,
    FakeLLM,
    FakeSearch,
    InMemoryEventBus,
    SequentialIds,
)


@pytest.mark.asyncio
async def test_workflow_runs_with_injected_ports(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")

    plan = Plan(
        blog_title="Ports and Adapters",
        reasoning="One section is enough for the wiring test.",
        audience="engineers",
        tone="Technical",
        tasks=[
            Task(
                id=1,
                title="The dependency rule",
                goal="Explain the dependency rule.",
                bullets=["domain", "ports", "adapters"],
                target_words=120,
            )
        ],
    )
    llm = FakeLLM(
        responses=["## The dependency rule\n\nPorts point inward."],
        structured={
            RouterDecision: RouterDecision(
                reasoning="No fresh sources needed.",
                needs_research=False,
                mode="closed_book",
                queries=[],
            ),
            Plan: plan,
            ImageDecisionList: ImageDecisionList(decisions=[]),
            SEOData: SEOData(
                meta_description="A deterministic workflow wiring test.",
                keywords="architecture, ports",
            ),
        },
    )
    container = build_container()
    container.llm = llm
    container.search = FakeSearch()
    container.image_generator = FakeImageGenerator()
    container.ids = SequentialIds("img")
    container.events = InMemoryEventBus()

    state = await run_workflow(
        "Ports and adapters",
        tone="Technical",
        user_id=1,
        job_id="job-wiring",
        container=container,
    )

    assert state["plan"].blog_title == "Ports and Adapters"
    assert "The dependency rule" in state["final"]
    assert state["seo"]["meta_description"].startswith("A deterministic")
    assert storage_service.read_blog(1, "job-wiring") == state["final"]
    assert llm.calls
