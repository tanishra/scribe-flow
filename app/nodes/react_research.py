"""Bounded ReAct-style research loop.

The loop is search-only, capped by steps and wall-clock time. It never exposes
arbitrary tools to the model.
"""

from __future__ import annotations

import asyncio

from langchain_core.messages import HumanMessage, SystemMessage

from ..domain.llm_roles import llm_role
from ..ports.llm import LLM
from ..ports.search import Search
from ..schemas.models import ReactAction
from ..services.logging_service import logger


class ReActResearch:
    def __init__(
        self,
        llm: LLM,
        search: Search,
        *,
        max_steps: int = 5,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.llm = llm
        self.search = search
        self.max_steps = max_steps
        self.timeout_seconds = timeout_seconds

    async def execute(self, queries: list[str]) -> list[dict]:
        results: list[dict] = []
        pending = [query for query in queries if query.strip()]
        steps = 0

        async def loop() -> None:
            nonlocal steps
            while steps < self.max_steps:
                if pending:
                    query = pending.pop(0)
                else:
                    action = await self._next_action(results)
                    if action.action != "search" or not action.query:
                        return
                    query = action.query
                steps += 1
                logger.info("ReAct research step %s: %s", steps, query)
                found = await self.search.search(query, max_results=6)
                results.extend(found)

        try:
            await asyncio.wait_for(loop(), timeout=self.timeout_seconds)
        except asyncio.TimeoutError:
            logger.warning(
                "ReAct research stopped after %.1fs at step %s.",
                self.timeout_seconds,
                steps,
            )
        return results

    async def _next_action(self, results: list[dict]) -> ReactAction:
        structured = self.llm.with_structured_output(ReactAction)
        with llm_role("research"):
            return await structured.ainvoke(
                [
                    SystemMessage(
                        content=(
                            "You are a search planner. Choose one next search query "
                            "or finish. Only search is available."
                        )
                    ),
                    HumanMessage(content=f"Results so far: {results[:8]}"),
                ]
            )
