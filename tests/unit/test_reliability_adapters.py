from types import SimpleNamespace

import pytest

from app.adapters.fallback_llm import FallbackLLM
from app.adapters.openai_llm import OpenAILLM
from app.domain.budgets import (
    BudgetExceeded,
    bind_budget,
    charge,
    reset_budget,
)
from app.domain.llm_roles import llm_role
from app.schemas.models import RouterDecision
from app.settings import get_settings
from tests.fakes import FakeLLM


class FailingLLM(FakeLLM):
    async def ainvoke(self, messages):
        raise RuntimeError("primary down")

    def with_structured_output(self, schema):
        class Failing:
            async def ainvoke(self, messages):
                raise RuntimeError("primary structured down")

        return Failing()


@pytest.mark.asyncio
async def test_fallback_llm_uses_the_secondary_model() -> None:
    fallback = FakeLLM(responses=["fallback text"])
    llm = FallbackLLM(FailingLLM(), fallback)

    response = await llm.ainvoke([])
    assert response.content == "fallback text"

    decision = RouterDecision(
        reasoning="fallback",
        needs_research=False,
        mode="closed_book",
    )
    fallback.structured = {RouterDecision: decision}
    result = await llm.with_structured_output(RouterDecision).ainvoke([])
    assert result is decision


def test_budget_charges_are_bounded_per_node_and_per_job() -> None:
    tokens = bind_budget(
        token_limit=10,
        cost_limit_usd=1.0,
        node_token_limit=5,
    )
    try:
        charge(5, 0.1, node="router")
        with pytest.raises(BudgetExceeded):
            charge(1, 0.0, node="router")
    finally:
        reset_budget(tokens)

    tokens = bind_budget(
        token_limit=5,
        cost_limit_usd=1.0,
        node_token_limit=100,
    )
    try:
        with pytest.raises(BudgetExceeded):
            charge(6)
    finally:
        reset_budget(tokens)


def test_llm_usage_is_bucketed_by_role() -> None:
    llm = OpenAILLM(get_settings())
    tokens = bind_budget(token_limit=1000, cost_limit_usd=10.0, node_token_limit=60)
    try:
        with llm_role("writer"):
            llm._charge_usage(
                SimpleNamespace(
                    usage_metadata={"input_tokens": 40, "output_tokens": 10, "total_tokens": 50}
                )
            )
        with llm_role("planner"):
            llm._charge_usage(
                SimpleNamespace(
                    usage_metadata={"input_tokens": 40, "output_tokens": 10, "total_tokens": 50}
                )
            )
        with llm_role("writer"):
            with pytest.raises(BudgetExceeded):
                llm._charge_usage(
                    SimpleNamespace(
                        usage_metadata={"input_tokens": 15, "output_tokens": 5, "total_tokens": 20}
                    )
                )
    finally:
        reset_budget(tokens)
