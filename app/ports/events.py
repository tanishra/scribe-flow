"""Event publisher port and per-job context for graph nodes."""

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass
from typing import Any, Callable, Optional, Protocol

from ..domain.jobs import JobCancelled


class EventPublisher(Protocol):
    async def publish(
        self,
        job_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> None: ...


class EventBus(EventPublisher, Protocol):
    async def list_after(
        self,
        job_id: str,
        after: int,
        limit: int = 200,
    ) -> list[Any]: ...

    async def prune(self, before: Any) -> int: ...


@dataclass(frozen=True)
class EventContext:
    job_id: str
    publisher: EventPublisher
    should_cancel: Optional[Callable[[], bool]] = None


_current_context: ContextVar[Optional[EventContext]] = ContextVar(
    "job_event_context",
    default=None,
)


def bind_events(
    job_id: str,
    publisher: EventPublisher,
    should_cancel: Optional[Callable[[], bool]] = None,
) -> Token:
    return _current_context.set(
        EventContext(
            job_id=job_id,
            publisher=publisher,
            should_cancel=should_cancel,
        )
    )


def reset_events(token: Token) -> None:
    _current_context.reset(token)


async def emit_event(
    event_type: str,
    payload: Optional[dict[str, Any]] = None,
) -> None:
    """Publish a progress event from a graph node.

    A cancellation check happens before each event, giving the worker frequent
    safe points without coupling nodes to the database.
    """
    context = _current_context.get()
    if context is None:
        return
    if context.should_cancel and context.should_cancel():
        raise JobCancelled()
    await context.publisher.publish(
        context.job_id,
        event_type,
        payload or {},
    )
