import asyncio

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


def _plan() -> Plan:
    return Plan(
        blog_title="Reliability",
        reasoning="One section for the resilience test.",
        audience="engineers",
        tone="Technical",
        tasks=[
            Task(
                id=1,
                title="Checkpointing",
                goal="Explain checkpointing.",
                bullets=["state", "resume", "thread"],
                target_words=120,
            )
        ],
    )


def _structured() -> dict:
    return {
        RouterDecision: RouterDecision(
            reasoning="No research.",
            needs_research=False,
            mode="closed_book",
            queries=[],
        ),
        Plan: _plan(),
        ImageDecisionList: ImageDecisionList(decisions=[]),
        SEOData: SEOData(
            meta_description="Resilient graph.",
            keywords="graph, resilience",
        ),
    }


def _container(monkeypatch, tmp_path, **settings_overrides):
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    container = build_container()
    settings_overrides.setdefault("enable_editor_pass", False)
    for key, value in settings_overrides.items():
        monkeypatch.setattr(container.settings, key, value)
    container.search = FakeSearch()
    container.image_generator = FakeImageGenerator()
    container.ids = SequentialIds("img")
    container.events = InMemoryEventBus()
    return container


class SlowWorkerLLM(FakeLLM):
    async def ainvoke(self, messages):
        text = " ".join(str(message.content) for message in messages)
        if "Section title:" in text:
            await asyncio.sleep(0.05)
        return await super().ainvoke(messages)


@pytest.mark.asyncio
async def test_graph_retries_a_transient_worker_error(monkeypatch, tmp_path) -> None:
    container = _container(
        monkeypatch,
        tmp_path,
        graph_node_retry_attempts=2,
    )

    def fail_once(_messages):
        raise RuntimeError("transient")

    llm = FakeLLM(
        responses=[fail_once, "## Checkpointing\n\nResumed."],
        structured=_structured(),
    )
    container.llm = llm

    state = await run_workflow(
        "Reliability",
        tone="Technical",
        user_id=1,
        job_id="job-retry",
        container=container,
    )

    assert "Resumed." in state["final"]
    assert llm.responses == []


@pytest.mark.asyncio
async def test_graph_resumes_from_a_checkpoint_after_a_crash(
    monkeypatch,
    tmp_path,
) -> None:
    container = _container(
        monkeypatch,
        tmp_path,
        graph_node_retry_attempts=1,
    )

    def crash(_messages):
        raise RuntimeError("worker died")

    llm = FakeLLM(
        responses=[crash],
        structured=_structured(),
    )
    container.llm = llm

    with pytest.raises(RuntimeError):
        await run_workflow(
            "Reliability",
            tone="Technical",
            user_id=1,
            job_id="job-resume",
            container=container,
        )
    calls_before = len(llm.calls)

    llm.responses = ["## Checkpointing\n\nResumed after crash."]
    state = await run_workflow(
        "Reliability",
        tone="Technical",
        user_id=1,
        job_id="job-resume",
        container=container,
        resume=True,
    )

    assert "Resumed after crash." in state["final"]
    # The router and orchestrator checkpoints were not replayed; only the
    # failed worker step and later reducer calls ran.
    assert len(llm.calls) - calls_before <= 3


@pytest.mark.asyncio
async def test_node_timeout_is_enforced(monkeypatch, tmp_path) -> None:
    container = _container(
        monkeypatch,
        tmp_path,
        graph_node_retry_attempts=1,
        graph_node_timeout_seconds=0.01,
    )
    container.llm = SlowWorkerLLM(structured=_structured())

    with pytest.raises(Exception) as exc:
        await run_workflow(
            "Reliability",
            tone="Technical",
            user_id=1,
            job_id="job-timeout",
            container=container,
        )
    assert "timeout" in type(exc.value).__name__.lower() or "time" in str(
        exc.value
    ).lower()


@pytest.mark.asyncio
async def test_outline_approval_interrupts_and_resumes(
    monkeypatch,
    tmp_path,
) -> None:
    container = _container(
        monkeypatch,
        tmp_path,
        enable_outline_approval=True,
    )
    container.llm = FakeLLM(
        responses=["## Checkpointing\n\nApproved."],
        structured=_structured(),
    )

    paused = await run_workflow(
        "Reliability",
        tone="Technical",
        user_id=1,
        job_id="job-approval",
        container=container,
    )
    assert paused.get("__interrupt__")

    resumed = await run_workflow(
        "Reliability",
        tone="Technical",
        user_id=1,
        job_id="job-approval",
        container=container,
        approval={"approved": True},
    )
    assert "Approved." in resumed["final"]
