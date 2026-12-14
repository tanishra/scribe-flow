import pytest

from app.schemas.models import EvidenceItem, Plan, Task
from app.services.citation_service import (
    CitationRegistry,
    check_url_liveness,
    evidence_id,
)
from app.services.quality_service import (
    append_missing_bullets,
    budget_bounds,
    build_article_schema,
    bullet_coverage,
    citation_claim_stub,
    citation_coverage,
    count_words,
    duplication_score,
    flesch_reading_ease,
    missing_structure,
    remove_duplicate_sentences,
    trim_to_word_budget,
)


def _task(
    task_id: int = 1,
    *,
    section_type: str = "introduction",
    target_words: int = 120,
    bullets: list[str] | None = None,
) -> Task:
    return Task(
        id=task_id,
        title="Section",
        section_type=section_type,
        goal="Goal",
        bullets=bullets or ["checkpointing", "resume", "thread id"],
        target_words=target_words,
    )


def test_word_budget_and_trimming_are_deterministic() -> None:
    bounds = budget_bounds(120, 0.15)
    assert bounds.minimum == 102
    assert bounds.maximum == 138

    text = " ".join(["word"] * 200)
    trimmed = trim_to_word_budget(text, 138)
    assert count_words(trimmed) <= 138


def test_bullet_coverage_detects_and_appends_missing_items() -> None:
    missing = bullet_coverage(
        "Checkpointing keeps the graph state.",
        ["checkpointing", "resume after crash", "thread id"],
    )
    assert "resume after crash" in missing
    assert "thread id" in missing

    repaired = append_missing_bullets("Body.", missing)
    assert "- resume after crash" in repaired
    assert bullet_coverage(repaired, ["resume after crash"]) == []


def test_duplicate_sentences_are_removed_from_later_sections() -> None:
    repeated = "This is a long repeated sentence that appears in both sections."
    sections = [
        (1, f"First section. {repeated}"),
        (2, f"Second section. {repeated} Unique ending sentence here."),
    ]
    assert duplication_score([content for _, content in sections]) > 0
    cleaned = remove_duplicate_sentences(sections)
    assert repeated not in cleaned[1][1]
    assert duplication_score([content for _, content in cleaned]) == 0


def test_structure_and_readability_checks() -> None:
    plan = Plan(
        blog_title="Quality",
        reasoning="Reason",
        audience="engineers",
        tone="Technical",
        tasks=[
            _task(1, section_type="introduction"),
            _task(2, section_type="conclusion"),
        ],
    )
    assert missing_structure(plan) == []

    no_structure = plan.model_copy(
        update={"tasks": [_task(1, section_type="core_concept")]}
    )
    assert missing_structure(no_structure) == ["introduction", "conclusion"]
    assert flesch_reading_ease("This is a simple sentence with short words.") > 0


def test_citation_registry_ids_are_stable_and_deduplicated() -> None:
    first = EvidenceItem(title="A", url="https://example.com/a")
    duplicate = EvidenceItem(title="A again", url="https://example.com/a")
    second = EvidenceItem(title="B", url="https://example.com/b")

    registry = CitationRegistry.build([first, duplicate, second])
    assert len(registry.entries()) == 2
    assert registry.get(evidence_id(first.url)).title == "A"
    assert evidence_id("https://example.com/a") == evidence_id(
        "https://example.com/a"
    )


@pytest.mark.asyncio
async def test_url_liveness_with_a_fake_checker() -> None:
    async def checker(url: str, timeout: float) -> bool:
        return "live" in url

    result = await check_url_liveness(
        ["https://live.example/a", "https://dead.example/b"],
        checker=checker,
    )
    assert result["https://live.example/a"] is True
    assert result["https://dead.example/b"] is False


def test_citation_coverage_and_schema_markup() -> None:
    assert citation_coverage([]) == 1.0
    assert citation_coverage([("a", ["E1"], True), ("b", [], False)]) == 0.5

    claims = citation_claim_stub(
        "A claim [Eabc123]. Another claim.",
        {"Eabc123"},
    )
    assert claims[0][2] is True

    schema = build_article_schema(
        title="Quality",
        description="A quality article.",
        slug="quality",
        keywords="quality, tests",
        canonical_url="https://app.example/share/job",
    )
    assert schema["@type"] == "Article"
    assert schema["keywords"] == ["quality", "tests"]
    assert schema["identifier"] == "quality"
