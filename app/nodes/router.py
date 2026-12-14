from langchain_core.messages import HumanMessage, SystemMessage

from ..domain.llm_roles import llm_role
from ..ports.events import emit_event
from ..ports.llm import LLM
from ..prompts.templates import ROUTER_SYSTEM
from ..schemas.models import RouterDecision, State
from ..schemas.node_io import RouterInput, RouterOutput
from ..services.logging_service import logger


class RouterNode:
    def __init__(self, llm: LLM):
        self.llm = llm

    async def __call__(self, state: State) -> dict:
        payload = RouterInput.model_validate(state)
        topic = payload.topic
        logger.info("--- ROUTER NODE START ---")
        logger.info(f"Processing topic: {topic}")
        await emit_event(
            "stage_started",
            {"stage": "routing", "message": "Router is choosing the research mode..."},
        )
        
        decider = self.llm.with_structured_output(RouterDecision)
        with llm_role("router"):
            decision = await decider.ainvoke(
                [
                    SystemMessage(content=ROUTER_SYSTEM),
                    HumanMessage(content=f"Topic: {topic}"),
                ]
            )

        logger.info(f"Router Decision: Mode={decision.mode}, Needs Research={decision.needs_research}")
        if decision.queries:
            logger.debug(f"Generated queries: {decision.queries}")
        await emit_event("thought", {"message": decision.reasoning})

        return RouterOutput(
            needs_research=decision.needs_research,
            mode=decision.mode,
            queries=decision.queries,
            thought=decision.reasoning,
        ).model_dump()

def route_next(state: State) -> str:
    next_node = "research" if state["needs_research"] else "orchestrator"
    logger.info(f"Routing to: {next_node}")
    return next_node
