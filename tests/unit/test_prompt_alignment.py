from typing import get_args

import pytest
from pydantic import ValidationError

from app.prompts.registry import prompt_registry
from app.schemas.models import (
    EvidencePack,
    ImageDecision,
    Plan,
    RouterDecision,
    SectionType,
    SEOData,
    Task,
)
from app.schemas.quality import SectionRepairResult


def test_prompt_required_fields_exist_in_schemas() -> None:
    models = {
        "router": RouterDecision,
        "researcher": EvidencePack,
        "orchestrator": Plan,
        "worker": Task,
        "decide_images": ImageDecision,
        "editor": SectionRepairResult,
        "seo": SEOData,
    }
    for name, model in models.items():
        spec = prompt_registry.get(name)
        missing = set(spec.required_fields) - set(model.model_fields)
        assert not missing, f"{name} prompt references unknown fields: {missing}"


def test_prompts_use_canonical_field_names() -> None:
    all_text = "\n".join(spec.template for spec in prompt_registry.all())
    assert "section_title" not in all_text
    assert "target_word_count" not in all_text
    assert "requires_citations" not in all_text
    assert "requires_citation" in all_text
    assert "target_words" in all_text
    assert "section_type" in all_text


def test_word_budget_and_section_types_match_the_schema() -> None:
    orchestrator = prompt_registry.get("orchestrator").template
    assert "120" in orchestrator and "450" in orchestrator
    assert "550" not in orchestrator

    for section_type in get_args(SectionType):
        assert section_type in orchestrator

    base = {
        "id": 1,
        "title": "Section",
        "goal": "Goal",
        "bullets": ["one", "two", "three"],
    }
    assert Task(**base, target_words=120).target_words == 120
    assert Task(**base, target_words=450).target_words == 450
    with pytest.raises(ValidationError):
        Task(**base, target_words=119)
    with pytest.raises(ValidationError):
        Task(**base, target_words=451)
