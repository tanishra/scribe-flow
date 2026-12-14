from datetime import datetime

import pytest

from app.adapters.kms_store import KMSStore
from app.ports.publishers import PublisherRegistry
from app.schemas.models import RouterDecision
from tests.fakes import (
    FakeClock,
    FakeImageGenerator,
    FakeLLM,
    FakePublisher,
    FakeSearch,
    InMemoryEventBus,
    InMemoryQueue,
    SequentialIds,
)


@pytest.mark.asyncio
async def test_llm_and_search_fakes_honor_their_ports() -> None:
    decision = RouterDecision(
        reasoning="reason",
        needs_research=False,
        mode="closed_book",
    )
    llm = FakeLLM(structured={RouterDecision: decision})
    result = await llm.with_structured_output(RouterDecision).ainvoke([])
    assert result is decision

    response = await llm.ainvoke([])
    assert response.content == "fake response"

    search = FakeSearch(results=[{"title": "one"}])
    assert await search.search("query", max_results=3) == [{"title": "one"}]
    assert search.queries == [("query", 3)]


@pytest.mark.asyncio
async def test_image_queue_event_and_publisher_fakes() -> None:
    image = FakeImageGenerator(b"bytes")
    assert await image.generate("prompt") == b"bytes"

    queue = InMemoryQueue()
    assert await queue.enqueue_generation("job", 1, 2.0)
    assert await queue.enqueue_recovery("job", None)
    assert queue.enqueued == [("job", 1, 2.0)]
    assert queue.recovered == [("job", None)]
    assert await queue.ready()
    await queue.close()
    assert queue.closed

    bus = InMemoryEventBus()
    await bus.publish("job", "thought", {"message": "hi"})
    assert len(await bus.list_after("job", 0, 10)) == 1

    publisher = FakePublisher()
    registry = PublisherRegistry({"devto": publisher})
    assert registry.get("devto") is publisher


def test_clock_ids_and_secret_store_contracts() -> None:
    clock = FakeClock(datetime(2026, 1, 1))
    assert clock.now().year == 2026

    ids = SequentialIds("job")
    assert ids.new_id() == "job-1"
    assert ids.new_id() == "job-2"

    store = KMSStore()
    ciphertext, version = store.encrypt("secret")
    assert store.decrypt(ciphertext, version) == "secret"
    assert store.mask("secret") == "••••cret"
