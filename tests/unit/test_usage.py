from types import SimpleNamespace

import pytest

from app.adapters.openai_llm import OpenAILLM
from app.database import get_session
from app.domain.llm_roles import bind_variant, reset_variant
from app.domain.usage import bind_usage, record_usage, reset_usage
from app.repositories.usage import UsageRepository
from app.services import usage_service
from app.settings import get_settings


def test_usage_context_writes_cost_events() -> None:
    token = bind_usage("job-usage", 7, usage_service.record, variant="variant")
    try:
        record_usage(
            provider="openai",
            model="gpt-test",
            operation="writer",
            input_tokens=100,
            output_tokens=50,
            estimated_cost_usd=0.012,
        )
    finally:
        reset_usage(token)

    with next(get_session()) as session:
        events = UsageRepository(session).list_for_job("job-usage")
    assert len(events) == 1
    assert events[0].variant == "variant"
    assert events[0].estimated_cost_usd == 0.012


def test_usage_repository_aggregates_by_job_and_model() -> None:
    token = bind_usage("job-cost", 8, usage_service.record)
    try:
        record_usage(
            provider="openai",
            model="good-model",
            operation="writer",
            input_tokens=10,
            output_tokens=5,
            estimated_cost_usd=0.01,
        )
        record_usage(
            provider="gemini",
            model="image-model",
            operation="image",
            image_count=1,
            estimated_cost_usd=0.04,
        )
    finally:
        reset_usage(token)

    with next(get_session()) as session:
        repo = UsageRepository(session)
        assert repo.total_cost(job_id="job-cost") == pytest.approx(0.05)
        assert repo.total_cost(user_id=8) >= 0.05
        assert any(row[1] == "good-model" for row in repo.totals_by_model())


def test_model_routing_uses_cheap_and_ab_models(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "openai_model", "strong")
    monkeypatch.setattr(settings, "openai_cheap_model", "cheap")
    monkeypatch.setattr(settings, "openai_ab_model", "experiment")
    monkeypatch.setattr(settings, "enable_model_ab", True)
    llm = OpenAILLM(settings)

    assert llm.model_for_role("router") == "cheap"
    assert llm.model_for_role("seo") == "cheap"
    assert llm.model_for_role("writer") == "strong"

    token = bind_variant("variant")
    try:
        assert llm.model_for_role("writer") == "experiment"
    finally:
        reset_variant(token)

    token = bind_variant("control")
    try:
        assert llm.model_for_role("writer") == "strong"
    finally:
        reset_variant(token)


def test_openai_usage_charge_records_event(monkeypatch) -> None:
    settings = get_settings()
    llm = OpenAILLM(settings)
    token = bind_usage("job-charge", 9, usage_service.record)
    try:
        llm._charge_usage(
            SimpleNamespace(
                usage_metadata={
                    "input_tokens": 100,
                    "output_tokens": 50,
                    "total_tokens": 150,
                }
            )
        )
    finally:
        reset_usage(token)
    with next(get_session()) as session:
        events = UsageRepository(session).list_for_job("job-charge")
    assert events[0].input_tokens == 100
    assert events[0].output_tokens == 50
