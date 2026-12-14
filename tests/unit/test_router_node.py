import pytest

from app.nodes.router import RouterNode
from app.schemas.models import RouterDecision
from tests.fakes import FakeLLM


@pytest.mark.asyncio
async def test_router_node_uses_the_injected_fake_llm() -> None:
    decision = RouterDecision(
        reasoning="The topic needs fresh sources.",
        needs_research=True,
        mode="open_book",
        queries=["latest architecture"],
    )
    llm = FakeLLM(structured={RouterDecision: decision})

    result = await RouterNode(llm)({"topic": "Architecture"})

    assert result["needs_research"] is True
    assert result["mode"] == "open_book"
    assert result["queries"] == ["latest architecture"]
    assert llm.calls
