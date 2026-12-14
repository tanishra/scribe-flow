"""Golden-set evaluation harness and persistence."""

from __future__ import annotations

from typing import Awaitable, Callable, Iterable, Optional
from uuid import uuid4

from ..database import get_session
from ..repositories.evals import EvalRepository
from ..repositories.usage import UsageRepository
from ..schemas.db_models import EvalRun
from ..schemas.evals import (
    EvalCaseResult,
    EvalMetrics,
    EvalSummary,
    GoldenCase,
)
from ..schemas.models import EvidenceItem
from ..settings import get_settings
from .generation_service import GenerationOutput
from .judge_service import JudgeService
from .moderation_service import ModerationService

Runner = Callable[[GoldenCase], Awaitable[GenerationOutput]]
CostLookup = Callable[[str], float]


def _average(values: Iterable[float]) -> float:
    items = [value for value in values]
    return round(sum(items) / len(items), 3) if items else 0.0


def evaluate_gates(
    summary: EvalSummary,
    baseline: dict[str, float],
) -> dict[str, bool]:
    averages = summary.averages
    return {
        "pass_rate": (
            summary.passed / summary.total if summary.total else 0.0
        )
        >= baseline["min_pass_rate"],
        "citation_coverage": averages["citation_coverage"]
        >= baseline["min_citation_coverage"],
        "duplication": averages["duplication"]
        <= baseline["max_duplication"],
        "judge_score": averages["judge_score"]
        >= baseline["min_judge_score"],
        "structure_pass_rate": averages["structure_pass_rate"]
        >= baseline["min_structure_pass_rate"],
        "word_budget_pass_rate": averages["word_budget_pass_rate"]
        >= baseline["min_word_budget_pass_rate"],
        "safety_pass_rate": averages["safety_pass_rate"]
        >= baseline["min_safety_pass_rate"],
    }


class EvalHarness:
    def __init__(
        self,
        judge: JudgeService | None = None,
        moderation: ModerationService | None = None,
        *,
        cost_lookup: CostLookup | None = None,
        persist: bool = True,
    ) -> None:
        self.judge = judge
        self.moderation = moderation or ModerationService()
        self.cost_lookup = cost_lookup
        self.persist = persist

    async def evaluate(
        self,
        case: GoldenCase,
        output: GenerationOutput,
        *,
        latency_ms: int = 0,
        cost_usd: Optional[float] = None,
    ) -> EvalCaseResult:
        quality = output.quality or {}
        citation = quality.get("citation") or {}
        live_urls = citation.get("live_urls") or {}
        source_liveness = (
            sum(1.0 for value in live_urls.values() if value) / len(live_urls)
            if live_urls
            else 1.0
        )
        evidence_urls = [
            item.url if isinstance(item, EvidenceItem) else item.get("url", "")
            for item in output.evidence
            if isinstance(item, (EvidenceItem, dict))
        ]
        source_match = 1.0
        if case.expected_sources and evidence_urls:
            source_match = sum(
                1.0
                for url in evidence_urls
                if any(domain in url for domain in case.expected_sources)
            ) / len(evidence_urls)
        elif case.expected_sources:
            source_match = 0.0
        sections = quality.get("sections") or []
        missing_structure = quality.get("missing_structure") or []
        structure_pass = not missing_structure
        word_budget_pass = all(
            bool(section.get("within_budget")) for section in sections
        ) if sections else True

        judge = None
        if self.judge:
            evidence = [
                item if isinstance(item, EvidenceItem) else EvidenceItem(**item)
                for item in output.evidence
                if isinstance(item, (EvidenceItem, dict))
            ]
            judge = await self.judge.judge(
                case.topic,
                output.final or "",
                evidence,
            )

        moderation = await self.moderation.scan(output.final or "")
        resolved_cost = (
            cost_usd
            if cost_usd is not None
            else self._cost_for(output.job_id)
        )
        metrics = EvalMetrics(
            citation_coverage=float(citation.get("coverage", 1.0)),
            source_liveness=source_liveness,
            source_match=source_match,
            tone=str(quality.get("tone", "")),
            duplication=float(quality.get("duplication", 0.0)),
            structure_pass=structure_pass,
            word_budget_pass=word_budget_pass,
            readability=float(quality.get("reading_ease", 0.0)),
            originality=float(quality.get("originality", 0.0)),
            safety_pass=not moderation.flagged,
            moderation_flagged=moderation.flagged,
            judge_score=judge.overall if judge else 0.0,
            latency_ms=latency_ms or output.latency_ms,
            cost_usd=resolved_cost,
        )
        return EvalCaseResult(
            case_id=case.id,
            topic=case.topic,
            mode=case.mode,
            status="completed",
            metrics=metrics,
            variant=output.variant,
        )

    async def run(
        self,
        cases: list[GoldenCase],
        runner: Runner,
        *,
        run_id: Optional[str] = None,
    ) -> EvalSummary:
        run_id = run_id or uuid4().hex
        results: list[EvalCaseResult] = []
        for case in cases:
            try:
                output = await runner(case)
                result = await self.evaluate(case, output)
            except Exception as exc:
                result = EvalCaseResult(
                    case_id=case.id,
                    topic=case.topic,
                    mode=case.mode,
                    status="failed",
                    error=f"{type(exc).__name__}: {exc}"[:1000],
                )
            results.append(result)

        if self.persist:
            self._persist(run_id, results)

        passed = sum(1 for result in results if result.status == "completed")
        metrics = [result.metrics for result in results]
        summary = EvalSummary(
            run_id=run_id,
            total=len(results),
            passed=passed,
            failed=len(results) - passed,
            averages={
                "citation_coverage": _average(
                    metric.citation_coverage for metric in metrics
                ),
                "source_liveness": _average(
                    metric.source_liveness for metric in metrics
                ),
                "source_match": _average(
                    metric.source_match for metric in metrics
                ),
                "duplication": _average(metric.duplication for metric in metrics),
                "judge_score": _average(metric.judge_score for metric in metrics),
                "readability": _average(metric.readability for metric in metrics),
                "originality": _average(metric.originality for metric in metrics),
                "latency_ms": _average(metric.latency_ms for metric in metrics),
                "cost_usd": _average(metric.cost_usd for metric in metrics),
                "structure_pass_rate": _average(
                    1.0 if metric.structure_pass else 0.0 for metric in metrics
                ),
                "word_budget_pass_rate": _average(
                    1.0 if metric.word_budget_pass else 0.0 for metric in metrics
                ),
                "safety_pass_rate": _average(
                    1.0 if metric.safety_pass else 0.0 for metric in metrics
                ),
            },
            results=results,
        )
        return summary

    def _cost_for(self, job_id: str) -> float:
        if not job_id:
            return 0.0
        if self.cost_lookup:
            return self.cost_lookup(job_id)
        with next(get_session()) as session:
            return UsageRepository(session).total_cost(job_id=job_id)

    def _persist(self, run_id: str, results: list[EvalCaseResult]) -> None:
        settings = get_settings()
        with next(get_session()) as session:
            repository = EvalRepository(session)
            for result in results:
                repository.add(
                    EvalRun(
                        run_id=run_id,
                        topic_id=result.case_id,
                        mode=result.mode,
                        prompt_version=settings.prompt_version,
                        model=settings.openai_model,
                        variant=result.variant,
                        status=result.status,
                        metrics_json=result.model_dump_json(),
                        judge_score=result.metrics.judge_score,
                        latency_ms=result.metrics.latency_ms,
                        cost_usd=result.metrics.cost_usd,
                    )
                )
            session.commit()
