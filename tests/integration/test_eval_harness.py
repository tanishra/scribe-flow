import pytest

from app.database import get_session
from app.repositories.evals import EvalRepository
from app.schemas.evals import GoldenCase
from app.services.eval_service import EvalHarness
from app.services.generation_service import GenerationOutput
from app.services.moderation_service import ModerationService
from evals.fakes import EvalJudge


@pytest.mark.asyncio
async def test_eval_harness_runs_cases_and_persists_results() -> None:
    case = GoldenCase(
        id="case-1",
        topic="Checkpointing",
        mode="closed_book",
        min_words=100,
    )

    async def runner(_case):
        return GenerationOutput(
            job_id="job-eval",
            final="# Checkpointing\n\nBody.",
            quality={
                "citation": {"coverage": 1.0, "unsupported": []},
                "sections": [{"within_budget": True}],
                "missing_structure": [],
                "duplication": 0.0,
                "reading_ease": 40.0,
                "originality": 0.0,
            },
        )

    summary = await EvalHarness(
        judge=EvalJudge(),  # type: ignore[arg-type]
        moderation=ModerationService(),
    ).run([case], runner, run_id="run-test")

    assert summary.total == 1
    assert summary.passed == 1
    assert summary.failed == 0
    assert summary.averages["citation_coverage"] == 1.0
    assert summary.averages["judge_score"] == 4.6

    with next(get_session()) as session:
        rows = EvalRepository(session).list_for_run("run-test")
    assert len(rows) == 1
    assert rows[0].topic_id == "case-1"
    assert rows[0].judge_score == 4.6
