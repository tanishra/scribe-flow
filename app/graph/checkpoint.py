"""LangGraph checkpointer selection and thread configuration."""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from typing import Any, Optional

from ..settings import Settings, get_settings

_checkpointer: Any = None
_checkpointer_stack: Optional[AsyncExitStack] = None
_checkpointer_lock = asyncio.Lock()


async def get_checkpointer(settings: Settings | None = None) -> Any:
    """Return a process-wide checkpointer.

    Postgres production uses ``AsyncPostgresSaver``. SQLite development and tests
    use the in-memory saver. The graph is always compiled with a checkpointer so
    interrupts and resume semantics are identical in both modes.
    """
    global _checkpointer, _checkpointer_stack
    if _checkpointer is not None:
        return _checkpointer

    resolved = settings or get_settings()
    async with _checkpointer_lock:
        if _checkpointer is not None:
            return _checkpointer

        if resolved.database_url.startswith("postgresql"):
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

            stack = AsyncExitStack()
            checkpointer = await stack.enter_async_context(
                AsyncPostgresSaver.from_conn_string(resolved.database_url)
            )
            await checkpointer.setup()
            _checkpointer_stack = stack
            _checkpointer = checkpointer
        else:
            from langgraph.checkpoint.memory import InMemorySaver

            _checkpointer = InMemorySaver()
        return _checkpointer


def thread_config(job_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": job_id}}


async def aclose_checkpointer() -> None:
    global _checkpointer, _checkpointer_stack
    if _checkpointer_stack is not None:
        await _checkpointer_stack.aclose()
    _checkpointer = None
    _checkpointer_stack = None


def reset_checkpointer() -> None:
    """Test hook for in-memory checkpointers."""
    global _checkpointer, _checkpointer_stack
    _checkpointer = None
    _checkpointer_stack = None
