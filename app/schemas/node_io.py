"""Explicit input/output schemas for every LangGraph node."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from .models import EvidenceItem, ImageSpec, Plan, Task


class RouterInput(BaseModel):
    topic: str


class RouterOutput(BaseModel):
    needs_research: bool
    mode: str
    queries: list[str] = Field(default_factory=list)
    thought: str = ""


class ResearchInput(BaseModel):
    topic: str
    queries: list[str] = Field(default_factory=list)
    mode: str = "closed_book"


class ResearchOutput(BaseModel):
    evidence: list[EvidenceItem] = Field(default_factory=list)
    thought: str = ""


class OrchestratorInput(BaseModel):
    topic: str
    mode: str = "closed_book"
    evidence: list[EvidenceItem] = Field(default_factory=list)
    user_tone: str = "Professional"


class OrchestratorOutput(BaseModel):
    plan: Plan
    thought: str = ""


class WorkerInput(BaseModel):
    task: Task
    plan: Plan
    evidence: list[EvidenceItem] = Field(default_factory=list)
    topic: str
    mode: str = "closed_book"
    previous_ending: str = ""
    next_goal: str = ""


class SectionWriterInput(BaseModel):
    plan: Plan
    topic: str
    mode: str = "closed_book"
    evidence: list[EvidenceItem] = Field(default_factory=list)


class WorkerOutput(BaseModel):
    sections: list[tuple[int, str]]


class ImageInput(BaseModel):
    spec: ImageSpec
    user_id: int = 0
    job_id: str = ""
    task_id: Optional[int] = None


class ImageOutput(BaseModel):
    image_results: list[tuple[str, str, bool, Optional[int]]]


class MergeInput(BaseModel):
    plan: Plan
    sections: list[tuple[int, str]]


class MergeOutput(BaseModel):
    merged_md: str


class DecideImagesInput(BaseModel):
    plan: Plan
    content: str = ""


class DecideImagesOutput(BaseModel):
    image_specs: list[dict[str, Any]] = Field(default_factory=list)


class FinalizeInput(BaseModel):
    plan: Plan
    sections: list[tuple[int, str]]
    image_results: list[tuple[str, str, bool, Optional[int]]] = Field(
        default_factory=list
    )
    user_id: int = 0
    job_id: str = ""
    edited_md: str = ""
    quality: dict[str, Any] = Field(default_factory=dict)


class FinalizeOutput(BaseModel):
    final: str
    seo: dict[str, Any]
    quality: dict[str, Any] = Field(default_factory=dict)


class EditorInput(BaseModel):
    plan: Plan
    sections: list[tuple[int, str]]
    evidence: list[EvidenceItem] = Field(default_factory=list)
    mode: str = "closed_book"
    topic: str = ""


class EditorOutput(BaseModel):
    sections: list[tuple[int, str]]
    edited_md: str
    quality: dict[str, Any] = Field(default_factory=dict)


class OutlineInput(BaseModel):
    plan: Plan


class OutlineOutput(BaseModel):
    plan: Optional[Plan] = None
