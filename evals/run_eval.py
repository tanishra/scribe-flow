"""Run the golden-set evaluation suite.

Usage:
    python evals/run_eval.py --fake
    python evals/run_eval.py --fake --check
    python evals/run_eval.py --live --limit 5
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.container import build_container
from app.database import create_db_and_tables
from app.schemas.evals import GoldenCase
from app.services.eval_service import EvalHarness, evaluate_gates
from app.services.generation_service import execute_generation
from app.services.judge_service import JudgeService
from app.services.moderation_service import ModerationService
from evals.fake_pipeline import run_case
from evals.fakes import EvalJudge

GOLDEN_SET = Path(__file__).with_name("golden_set.json")
DEFAULT_BASELINE = Path(__file__).with_name("baseline.json")


def _load_cases(limit: int | None) -> list[GoldenCase]:
    raw = json.loads(GOLDEN_SET.read_text())
    cases = [GoldenCase.model_validate(item) for item in raw]
    return cases[:limit] if limit else cases


async def _run(args) -> dict:
    cases = _load_cases(args.limit)
    create_db_and_tables()

    if args.fake:
        async def runner(case):
            output, _latency = await run_case(case)
            return output

        harness = EvalHarness(
            judge=EvalJudge(),  # type: ignore[arg-type]
            moderation=ModerationService(),
        )
    else:
        container = build_container()

        async def runner(case):
            return await execute_generation(
                f"eval-{case.id}",
                case.topic,
                case.tone,
                user_id=0,
                container=container,
            )

        harness = EvalHarness(
            judge=JudgeService(container.llm),
            moderation=container.moderation,
        )

    summary = await harness.run(cases, runner, run_id=args.run_id)
    baseline = json.loads(Path(args.baseline).read_text())
    summary.gates = evaluate_gates(summary, baseline)
    return summary.model_dump()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fake", action="store_true", default=True)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    args = parser.parse_args()
    if args.live:
        args.fake = False

    summary = asyncio.run(_run(args))
    print(
        json.dumps(
            {
                key: value
                for key, value in summary.items()
                if key != "results"
            },
            indent=2,
            sort_keys=True,
        )
    )
    failures = [
        result
        for result in summary["results"]
        if result["status"] != "completed"
    ]
    if failures:
        print("\nFailed cases:")
        for failure in failures:
            print(f"- {failure['case_id']}: {failure['error']}")

    if args.check and not all(summary["gates"].values()):
        print("\nEval gates failed.", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
