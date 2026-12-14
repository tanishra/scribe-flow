import asyncio

from langchain_core.messages import HumanMessage, SystemMessage

from ..ports.events import emit_event
from ..ports.llm import LLM
from ..ports.search import Search
from ..prompts.templates import RESEARCH_SYSTEM
from ..schemas.models import EvidencePack, State
from ..services.logging_service import logger


class ResearcherNode:
    def __init__(self, llm: LLM, search: Search):
        self.llm = llm
        self.search = search

    async def __call__(self, state: State) -> dict:
        queries = (state.get("queries", []) or [])
        logger.info("--- RESEARCHER NODE START ---")
        logger.info(f"Executing {len(queries)} queries in parallel.")
        await emit_event(
            "stage_started",
            {
                "stage": "research",
                "message": f"Researcher is running {len(queries)} search queries...",
            },
        )
        
        # Parallel execution of searches
        tasks = [self.search.search(q, max_results=6) for q in queries]
        results = await asyncio.gather(*tasks)
        
        raw_results = []
        for r in results:
            raw_results.extend(r)

        if not raw_results:
            logger.warning("No raw research results found.")
            await emit_event("evidence_found", {"count": 0, "evidence": []})
            return {"evidence": []}

        logger.info(f"Total raw results collected: {len(raw_results)}. Synthesizing...")

        # Structured output synthesis
        extractor = self.llm.with_structured_output(EvidencePack)
        pack = await extractor.ainvoke(
            [
                SystemMessage(content=RESEARCH_SYSTEM),
                HumanMessage(content=f"Raw results: {raw_results}"),
            ]
        )

        # Deduplicate by URL
        dedup = {}
        for e in pack.evidence:
            if e.url:
                dedup[e.url] = e

        logger.info(f"Synthesis complete. Deduplicated into {len(dedup)} evidence items.")
        await emit_event("thought", {"message": pack.reasoning})
        await emit_event(
            "evidence_found",
            {
                "count": len(dedup),
                "evidence": [item.model_dump() for item in dedup.values()],
            },
        )
        return {
            "evidence": list(dedup.values()),
            "thought": pack.reasoning
        }
