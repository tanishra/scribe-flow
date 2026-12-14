import pytest

from app.domain.jobs import JobCancelled
from app.ports.events import bind_events, emit_event, reset_events


class FakePublisher:
    def __init__(self):
        self.events = []

    async def publish(self, job_id, event_type, payload):
        self.events.append((job_id, event_type, payload))


@pytest.mark.asyncio
async def test_emit_event_uses_bound_context() -> None:
    publisher = FakePublisher()
    token = bind_events("job-1", publisher)
    try:
        await emit_event("thought", {"message": "hello"})
    finally:
        reset_events(token)

    assert publisher.events == [("job-1", "thought", {"message": "hello"})]


@pytest.mark.asyncio
async def test_emit_event_checks_cancellation() -> None:
    publisher = FakePublisher()
    token = bind_events("job-1", publisher, should_cancel=lambda: True)
    try:
        with pytest.raises(JobCancelled):
            await emit_event("thought", {"message": "never sent"})
    finally:
        reset_events(token)

    assert publisher.events == []


@pytest.mark.asyncio
async def test_emit_event_without_context_is_noop() -> None:
    await emit_event("thought", {"message": "ignored"})
