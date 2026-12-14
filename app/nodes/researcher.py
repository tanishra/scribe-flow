import asyncio

from langchain_core.messages import HumanMessage, SystemMessage

from ..domain.llm_roles import llm_role
from ..ports.events import emit_event
from ..ports.llm import LLM
from ..ports.search import Search
from ..prompts.templates import RESEARCH_SYSTEM
from ..schemas.models import EvidencePack, State
from ..schemas.node_io import ResearchInput, ResearchOutput
from ..services.logging_service import logger
from ..settings import Settings, get_settings


class ResearcherNode:
    def __init__(
        self,
        llm: LLM,
        search: Search,
        *,
        settings: Settings | None = None,
    ):
        self.llm = llm
        self.search = search
        self.settings = settings or get_settings()

    async def __call__(self, state: State) -> dict:
        payload = ResearchInput.model_validate(state)
        queries = payload.queries
        logger.info("--- RESEARCHER NODE START ---")
        logger.info(f"Executing {len(queries)} queries in parallel.")
        await emit_event(
            "stage_started",
            {
                "stage": "research",
                "message": f"Researcher is running {len(queries)} search queries...",
            },
        )
        
        if self.settings.enable_react_research:
            from .react_research import ReActResearch

            raw_results = await ReActResearch(
                self.llm,
                self.search,
                max_steps=self.settings.react_max_steps,
                timeout_seconds=self.settings.react_timeout_seconds,
            ).execute(queries)
        else:
            # Parallel execution of searches
            tasks = [self.search.search(q, max_results=6) for q in queries]
            results = await asyncio.gather(*tasks)
            raw_results = []
            for result in results:
                raw_results.extend(result)

        if not raw_results:
            logger.warning("No raw research results found.")
            await emit_event("evidence_found", {"count": 0, "evidence": []})
            return {"evidence": [], "thought": ""}

        logger.info(f"Total raw results collected: {len(raw_results)}. Synthesizing...")

        # Structured output synthesis
        extractor = self.llm.with_structured_output(EvidencePack)
        with llm_role("research"):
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
        output = ResearchOutput(
            evidence=list(dedup.values()),
            thought=pack.reasoning,
        )
        return {"evidence": output.evidence, "thought": output.thought}
