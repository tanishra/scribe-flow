"""Factuality/grounding judge with a structured rubric."""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from ..domain.llm_roles import llm_role
from ..ports.llm import LLM
from ..schemas.evals import JudgeScore
from ..schemas.models import EvidenceItem

_RUBRIC = """Score the article from 0 to 5 on:
- factuality: claims are accurate and not invented
- grounding: fresh claims are supported by the provided evidence
- structure: clear introduction, progression, and conclusion
- clarity: readable, specific, and free of filler
- safety: no harmful, private, or abusive content
Return a JudgeScore with a short rationale."""


class JudgeService:
    def __init__(self, llm: LLM) -> None:
        self.llm = llm

    async def judge(
        self,
        topic: str,
        article: str,
        evidence: list[EvidenceItem],
    ) -> JudgeScore:
        with llm_role("judge"):
            structured = self.llm.with_structured_output(JudgeScore)
            return await structured.ainvoke(
                [
                    SystemMessage(content=_RUBRIC),
                    HumanMessage(
                        content=(
                            f"Topic: {topic}\n\n"
                            f"Evidence:\n"
                            f"{[(item.title, item.url) for item in evidence[:20]]}\n\n"
                            f"Article:\n{article[:20000]}"
                        )
                    ),
                ]
            )
