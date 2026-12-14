"""Quality, citation, and editor result schemas."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SectionQuality(BaseModel):
    task_id: int
    title: str
    section_type: str = "core_concept"
    word_count: int = 0
    target_words: int = 0
    min_words: int = 0
    max_words: int = 0
    within_budget: bool = False
    missing_bullets: List[str] = Field(default_factory=list)
    requires_citation: bool = False
    has_citation: bool = False
    reading_ease: float = 0.0


class QualityIssue(BaseModel):
    code: str
    message: str
    task_id: Optional[int] = None


class CitationClaim(BaseModel):
    claim: str
    evidence_ids: List[str] = Field(default_factory=list)
    supported: bool = False


class CitationReport(BaseModel):
    claims: List[CitationClaim] = Field(default_factory=list)
    coverage: float = 1.0
    unsupported: List[str] = Field(default_factory=list)
    live_urls: Dict[str, bool] = Field(default_factory=dict)
    checked_urls: int = 0


class QualityReport(BaseModel):
    mode: str = "closed_book"
    sections: List[SectionQuality] = Field(default_factory=list)
    duplication: float = 0.0
    duplication_threshold: float = 0.2
    missing_structure: List[str] = Field(default_factory=list)
    citation: CitationReport = Field(default_factory=CitationReport)
    citation_coverage_target: float = 0.9
    reading_ease: float = 0.0
    originality: float = 0.0
    originality_threshold: float = 0.5
    tone: str = ""
    pii_findings: List[str] = Field(default_factory=list)
    issues: List[QualityIssue] = Field(default_factory=list)
    editor_attempts: int = 0


class EditorResult(BaseModel):
    content: str = ""
    issues: List[QualityIssue] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)


class SectionRepairResult(BaseModel):
    content: str = ""
    notes: List[str] = Field(default_factory=list)


class ClaimAuditResult(BaseModel):
    claims: List[CitationClaim] = Field(default_factory=list)


class SeoResult(BaseModel):
    meta_description: str = ""
    keywords: str = ""
    slug: str = ""
    keyword_clusters: List[str] = Field(default_factory=list)
    schema_markup: Dict[str, Any] = Field(default_factory=dict)
