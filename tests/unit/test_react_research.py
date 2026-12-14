import asyncio

import pytest

from app.nodes.react_research import ReActResearch
from app.schemas.models import ReactAction
from tests.fakes import FakeLLM, FakeSearch


@pytest.mark.asyncio
async def test_react_research_stops_at_the_step_cap() -> None:
    actions = [
        ReactAction(action="search", query=f"q{index}", reasoning="more")
        for index in range(10)
    ]
    llm = FakeLLM(
        structured={ReactAction: lambda _messages: actions.pop(0)}
    )
    search = FakeSearch(results=[{"title": "result", "url": "https://x"}])

    results = await ReActResearch(
        llm,
        search,
        max_steps=3,
        timeout_seconds=5,
    ).execute(["initial"])

    assert len(search.queries) == 3
    assert len(results) == 3


@pytest.mark.asyncio
async def test_react_research_honors_timeout() -> None:
    class SlowSearch(FakeSearch):
        async def search(self, query, max_results=5):
            await asyncio.sleep(0.05)
            return await super().search(query, max_results)

    llm = FakeLLM(
        structured={
            ReactAction: ReactAction(action="search", query="next")
        }
    )
    results = await ReActResearch(
        llm,
        SlowSearch(results=[{"title": "slow"}]),
        max_steps=5,
        timeout_seconds=0.01,
    ).execute(["initial"])

    assert results == []


@pytest.mark.asyncio
async def test_react_research_can_finish_without_searching() -> None:
    llm = FakeLLM(
        structured={ReactAction: ReactAction(action="finish")}
    )
    search = FakeSearch()

    results = await ReActResearch(
        llm,
        search,
        max_steps=5,
    ).execute([])

    assert results == []
    assert search.queries == []
