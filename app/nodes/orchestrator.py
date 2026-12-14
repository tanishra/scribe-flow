from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Send

from ..ports.events import emit_event
from ..prompts.templates import ORCHESTRATION_PROMPT
from ..schemas.models import Plan, State
from ..services.llm_service import get_llm
from ..services.logging_service import logger


class OrchestratorNode:
    def __init__(self):
        self.llm = get_llm()

    async def __call__(self, state: State) -> dict:
        logger.info("--- ORCHESTRATOR NODE START ---")
        planner = self.llm.with_structured_output(Plan)
        evidence = state.get("evidence", [])
        mode = state.get("mode", "closed_book")
        requested_tone = state.get("user_tone", "Professional")

        logger.info(f"Planning blog for topic with {len(evidence)} evidence items in {mode} mode. Tone: {requested_tone}")
        await emit_event(
            "stage_started",
            {
                "stage": "planning",
                "message": "Orchestrator is architecting the blog structure...",
            },
        )

        plan = await planner.ainvoke(
            [
                SystemMessage(content=ORCHESTRATION_PROMPT),
                HumanMessage(
                    content=(
                        f"Topic: {state['topic']}\n"
                        f"Requested Tone: {requested_tone}\n"
                        f"Mode: {mode}\n"
                        f"Evidence (ONLY use for fresh claims; may be empty):"
                        f"{[e.model_dump() for e in evidence][:16]}"
                    )
                ),
            ]
        )
        # Ensure the plan object carries the requested tone forward
        plan.tone = requested_tone
        logger.info(f"Plan generated: '{plan.blog_title}' with {len(plan.tasks)} tasks.")
        await emit_event("plan_created", {"plan": plan.model_dump()})
        await emit_event("thought", {"message": plan.reasoning})
        return {
            "plan": plan,
            "thought": plan.reasoning
        }

def fanout(state: State):
    tasks = state["plan"].tasks
    logger.info(f"Fanning out {len(tasks)} tasks to Workers.")
    return [
        Send(
            "worker",
            {
                "task": task.model_dump(),
                "topic": state["topic"],
                "mode": state["mode"],
                "plan": state["plan"].model_dump(),
                "evidence": [e.model_dump() for e in state.get("evidence", [])],
            },
        )
        for task in tasks
    ]
