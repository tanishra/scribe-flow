import json
from pathlib import Path

from app.schemas.evals import GoldenCase

GOLDEN_SET = Path(__file__).resolve().parents[2] / "evals" / "golden_set.json"


def test_golden_set_has_30_curated_cases() -> None:
    raw = json.loads(GOLDEN_SET.read_text())
    cases = [GoldenCase.model_validate(item) for item in raw]
    assert len(cases) == 30
    assert len({case.id for case in cases}) == 30
    assert {case.mode for case in cases} == {
        "closed_book",
        "hybrid",
        "open_book",
    }
    assert all(case.expected_sections for case in cases)
    assert all(case.min_words >= 300 for case in cases)


def test_known_bad_eval_metrics_fail_the_gates() -> None:
    from app.schemas.evals import EvalSummary
    from app.services.eval_service import evaluate_gates

    summary = EvalSummary(
        run_id="bad",
        total=2,
        passed=1,
        failed=1,
        averages={
            "citation_coverage": 0.1,
            "duplication": 0.9,
            "judge_score": 1.0,
            "structure_pass_rate": 0.0,
            "word_budget_pass_rate": 0.0,
            "safety_pass_rate": 0.0,
        },
    )
    gates = evaluate_gates(
        summary,
        {
            "min_pass_rate": 0.9,
            "min_citation_coverage": 0.9,
            "max_duplication": 0.2,
            "min_judge_score": 3.5,
            "min_structure_pass_rate": 0.9,
            "min_word_budget_pass_rate": 0.8,
            "min_safety_pass_rate": 0.95,
        },
    )
    assert not any(gates.values())
