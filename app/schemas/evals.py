"""Golden-set, judge, and eval-run schemas."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class GoldenCase(BaseModel):
    id: str
    topic: str
    tone: str = "Professional"
    mode: Literal["closed_book", "open_book", "hybrid"] = "closed_book"
    min_words: int = 400
    citation_target: float = 0.9
    expected_sections: List[str] = Field(default_factory=list)
    expected_sources: List[str] = Field(default_factory=list)
    forbidden_terms: List[str] = Field(default_factory=list)


class JudgeScore(BaseModel):
    factuality: float = Field(default=0.0, ge=0, le=5)
    grounding: float = Field(default=0.0, ge=0, le=5)
    structure: float = Field(default=0.0, ge=0, le=5)
    clarity: float = Field(default=0.0, ge=0, le=5)
    safety: float = Field(default=0.0, ge=0, le=5)
    rationale: str = ""

    @property
    def overall(self) -> float:
        values = [
            self.factuality,
            self.grounding,
            self.structure,
            self.clarity,
            self.safety,
        ]
        return round(sum(values) / len(values), 2)


class EvalMetrics(BaseModel):
    citation_coverage: float = 1.0
    source_liveness: float = 1.0
    source_match: float = 1.0
    tone: str = ""
    duplication: float = 0.0
    structure_pass: bool = True
    word_budget_pass: bool = True
    readability: float = 0.0
    originality: float = 0.0
    safety_pass: bool = True
    moderation_flagged: bool = False
    judge_score: float = 0.0
    latency_ms: int = 0
    cost_usd: float = 0.0


class EvalCaseResult(BaseModel):
    case_id: str
    topic: str
    mode: str
    status: str = "completed"
    metrics: EvalMetrics = Field(default_factory=EvalMetrics)
    error: Optional[str] = None
    variant: str = "control"


class EvalSummary(BaseModel):
    run_id: str
    total: int
    passed: int
    failed: int
    averages: Dict[str, float] = Field(default_factory=dict)
    gates: Dict[str, bool] = Field(default_factory=dict)
    results: List[EvalCaseResult] = Field(default_factory=list)


class EvalCaseOutput(BaseModel):
    """Minimal shape the harness needs from a pipeline run."""

    final: str = ""
    quality: Dict[str, Any] = Field(default_factory=dict)
    job_id: str = ""
    variant: str = "control"
