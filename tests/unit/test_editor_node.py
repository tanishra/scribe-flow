import pytest

from app.nodes.editor import EditorNode
from app.schemas.models import EvidenceItem, Plan, Task
from app.schemas.quality import CitationClaim, ClaimAuditResult, SectionRepairResult
from app.services.citation_service import evidence_id
from app.services.quality_service import (
    bullet_coverage,
    count_words,
    duplication_score,
)
from app.settings import get_settings
from tests.fakes import FakeLLM


def _plan(task: Task | None = None) -> Plan:
    return Plan(
        blog_title="Quality",
        reasoning="Reason",
        audience="engineers",
        tone="Technical",
        tasks=[
            task
            or Task(
                id=1,
                title="Checkpointing",
                section_type="introduction",
                goal="Explain checkpointing.",
                bullets=[
                    "checkpointing keeps state",
                    "resume after crash",
                    "thread id names the cursor",
                ],
                target_words=120,
                requires_citation=True,
            )
        ],
    )


def _repaired_section(identifier: str) -> str:
    parts = [
        "checkpointing keeps state resume after crash thread id names the cursor",
        f"[{identifier}]",
    ]
    filler = ["detail"] * (120 - count_words(" ".join(parts)))
    return " ".join([*parts, *filler])


@pytest.mark.asyncio
async def test_editor_repairs_budget_bullets_and_citations(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "enable_url_liveness_check", False)
    evidence = EvidenceItem(
        title="Checkpointing",
        url="https://example.com/checkpoints",
    )
    identifier = evidence_id(evidence.url)
    repaired = _repaired_section(identifier)
    llm = FakeLLM(
        structured={
            SectionRepairResult: SectionRepairResult(content=repaired),
            ClaimAuditResult: ClaimAuditResult(
                claims=[
                    CitationClaim(
                        claim="Checkpointing keeps state.",
                        evidence_ids=[identifier],
                        supported=True,
                    )
                ]
            ),
        }
    )

    result = await EditorNode(llm, settings=settings)(
        {
            "plan": _plan(),
            "sections": [(1, "Short draft.")],
            "evidence": [evidence],
            "mode": "hybrid",
            "topic": "Quality",
        }
    )

    section = result["sections"][0][1]
    assert 102 <= count_words(section) <= 138
    assert bullet_coverage(
        section,
        [
            "checkpointing keeps state",
            "resume after crash",
            "thread id names the cursor",
        ],
    ) == []
    assert result["quality"]["citation"]["coverage"] == 1.0
    assert result["quality"]["editor_attempts"] >= 1


@pytest.mark.asyncio
async def test_editor_removes_duplicates_and_flags_unsupported_claims(
    monkeypatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "enable_url_liveness_check", False)
    repeated = (
        "This exact repeated sentence appears in both sections and should be "
        "removed by the deterministic editor pass."
    )
    llm = FakeLLM(
        structured={
            SectionRepairResult: SectionRepairResult(content=""),
            ClaimAuditResult: ClaimAuditResult(
                claims=[
                    CitationClaim(
                        claim="An unsupported claim.",
                        evidence_ids=[],
                        supported=False,
                    )
                ]
            ),
        }
    )
    plan = Plan(
        blog_title="Duplicates",
        reasoning="Reason",
        audience="engineers",
        tone="Technical",
        tasks=[
            Task(
                id=1,
                title="One",
                section_type="introduction",
                goal="One",
                bullets=["one", "two", "three"],
                target_words=120,
            ),
            Task(
                id=2,
                title="Two",
                section_type="conclusion",
                goal="Two",
                bullets=["one", "two", "three"],
                target_words=120,
            ),
        ],
    )

    result = await EditorNode(llm, settings=settings)(
        {
            "plan": plan,
            "sections": [
                (1, f"First section. {repeated}"),
                (2, f"Second section. {repeated} Unique ending."),
            ],
            "evidence": [],
            "mode": "open_book",
            "topic": "Duplicates",
        }
    )

    assert duplication_score(
        [content for _, content in result["sections"]]
    ) == 0
    assert "An unsupported claim." in result["quality"]["citation"]["unsupported"]
    assert any(
        issue["code"] == "unsupported_claim"
        for issue in result["quality"]["issues"]
    )


@pytest.mark.asyncio
async def test_editor_marks_dead_cited_urls_unsupported(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "enable_url_liveness_check", True)
    evidence = EvidenceItem(title="Dead", url="https://dead.example/x")
    identifier = evidence_id(evidence.url)

    async def dead_checker(url: str, timeout: float) -> bool:
        return False

    llm = FakeLLM(
        structured={
            SectionRepairResult: SectionRepairResult(content=""),
            ClaimAuditResult: ClaimAuditResult(
                claims=[
                    CitationClaim(
                        claim="A cited claim.",
                        evidence_ids=[identifier],
                        supported=True,
                    )
                ]
            ),
        }
    )

    result = await EditorNode(
        llm,
        settings=settings,
        url_checker=dead_checker,
    )(
        {
            "plan": _plan(),
            "sections": [(1, f"Claim [{identifier}].")],
            "evidence": [evidence],
            "mode": "hybrid",
            "topic": "Quality",
        }
    )

    assert result["quality"]["citation"]["live_urls"] == {
        "https://dead.example/x": False
    }
    assert result["quality"]["citation"]["coverage"] == 0.0


@pytest.mark.asyncio
async def test_closed_book_does_not_require_citations(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "enable_url_liveness_check", False)
    llm = FakeLLM(
        structured={
            SectionRepairResult: SectionRepairResult(content=""),
            ClaimAuditResult: ClaimAuditResult(
                claims=[CitationClaim(claim="Evergreen claim.", supported=False)]
            ),
        }
    )

    result = await EditorNode(llm, settings=settings)(
        {
            "plan": _plan(
                Task(
                    id=1,
                    title="Evergreen",
                    section_type="introduction",
                    goal="Explain.",
                    bullets=["one", "two", "three"],
                    target_words=120,
                )
            ),
            "sections": [(1, "Evergreen body.")],
            "evidence": [],
            "mode": "closed_book",
            "topic": "Quality",
        }
    )
    assert result["quality"]["citation"]["coverage"] == 1.0
    assert result["quality"]["citation"]["unsupported"] == []
