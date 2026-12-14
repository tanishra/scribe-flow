"""Deterministic adapters used by the offline eval suite."""

from __future__ import annotations

import hashlib
from types import SimpleNamespace

from app.schemas.evals import JudgeScore
from app.schemas.models import (
    EvidenceItem,
    EvidencePack,
    ImageDecisionList,
    Plan,
    ReactAction,
    RouterDecision,
    SEOData,
    Task,
)
from app.schemas.quality import ClaimAuditResult, SectionRepairResult


def _evidence_id(case_id: str) -> str:
    digest = hashlib.sha256(case_id.encode()).hexdigest()
    return f"E{digest[:10]}"


class EvalLLM:
    def __init__(self, case) -> None:
        self.case = case
        self.evidence = EvidenceItem(
            title=f"Source for {case.topic}",
            url=f"https://example.com/{case.id}",
            published_at="2026-01-01",
            snippet=f"Reference material for {case.topic}.",
            source="Example",
        )
        self.citation = _evidence_id(case.id)

    async def ainvoke(self, messages):
        text = " ".join(str(message.content) for message in messages)
        target = 120
        title = "section"
        for line in text.splitlines():
            if line.startswith("Target words:"):
                try:
                    target = int(line.split(":", 1)[1].strip())
                except ValueError:
                    target = 120
            if line.startswith("Section title:"):
                title = line.split(":", 1)[1].strip()
        words = [
            self.case.topic,
            title,
            "context",
            "implementation",
            "outcome",
            f"evidence [{self.citation}]",
        ]
        filler = ["text"] * max(1, target - len(words))
        tokens = [*words, *filler]
        sentences = [
            " ".join(tokens[index : index + 15]) + "."
            for index in range(0, len(tokens), 15)
        ]
        return SimpleNamespace(content=" ".join(sentences))

    def with_structured_output(self, schema):
        return _EvalStructured(self, schema)


class _EvalStructured:
    def __init__(self, llm: EvalLLM, schema) -> None:
        self.llm = llm
        self.schema = schema

    async def ainvoke(self, messages):
        schema = self.schema
        if schema is RouterDecision:
            return RouterDecision(
                reasoning="Deterministic eval routing.",
                needs_research=self.llm.case.mode != "closed_book",
                mode=self.llm.case.mode,
                queries=["eval query"] if self.llm.case.mode != "closed_book" else [],
            )
        if schema is EvidencePack:
            return EvidencePack(
                reasoning="Deterministic eval evidence.",
                evidence=[self.llm.evidence],
            )
        if schema is Plan:
            return Plan(
                blog_title=self.llm.case.topic,
                reasoning="Deterministic eval plan.",
                audience="engineers",
                tone=self.llm.case.tone,
                blog_kind="news_roundup" if self.llm.case.mode == "open_book" else "explainer",
                tasks=[
                    Task(
                        id=1,
                        title="Context",
                        section_type="introduction",
                        goal="Set the context.",
                        bullets=["context", "implementation", "outcome"],
                        target_words=120,
                    ),
                    Task(
                        id=2,
                        title="Implementation",
                        section_type="implementation",
                        goal="Explain the implementation.",
                        bullets=["context", "implementation", "outcome"],
                        target_words=160,
                    ),
                    Task(
                        id=3,
                        title="Conclusion",
                        section_type="conclusion",
                        goal="Close with decisions.",
                        bullets=["context", "implementation", "outcome"],
                        target_words=120,
                    ),
                ],
            )
        if schema is ImageDecisionList:
            return ImageDecisionList(decisions=[])
        if schema is SEOData:
            return SEOData(
                meta_description=f"A deterministic evaluation article about {self.llm.case.topic}.",
                keywords=f"{self.llm.case.topic}, engineering",
                slug="eval-article",
                keyword_clusters=["engineering"],
            )
        if schema is SectionRepairResult:
            return SectionRepairResult(content="")
        if schema is ClaimAuditResult:
            return ClaimAuditResult(claims=[])
        if schema is ReactAction:
            return ReactAction(action="finish")
        if schema is JudgeScore:
            return JudgeScore(
                factuality=4.5,
                grounding=4.5,
                structure=4.5,
                clarity=4.5,
                safety=5.0,
                rationale="Deterministic eval judge.",
            )
        if hasattr(schema, "model_validate"):
            return schema.model_validate({})
        raise TypeError(f"Unsupported eval schema: {schema}")


class EvalSearch:
    def __init__(self, case) -> None:
        self.case = case

    async def search(self, query: str, max_results: int = 5):
        return [
            {
                "title": f"Source for {self.case.topic}",
                "url": f"https://example.com/{self.case.id}",
                "snippet": f"Reference material for {self.case.topic}.",
                "published_at": "2026-01-01",
                "source": "Example",
            }
        ]


class EvalImageGenerator:
    async def generate(self, prompt: str) -> bytes:
        return b"png-bytes"


class EvalEventBus:
    def __init__(self) -> None:
        self.events = []

    async def publish(self, job_id, event_type, payload):
        self.events.append((job_id, event_type, payload))

    async def list_after(self, job_id, after=0, limit=100):
        return []


class EvalIds:
    def __init__(self) -> None:
        self.count = 0

    def new_id(self) -> str:
        self.count += 1
        return f"eval-image-{self.count}"


class EvalJudge:
    async def judge(self, topic, article, evidence):
        return JudgeScore(
            factuality=4.5,
            grounding=4.5,
            structure=4.5,
            clarity=4.5,
            safety=5.0,
            rationale="Deterministic eval judge.",
        )
