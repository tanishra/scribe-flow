from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Send

from ..ports.events import emit_event
from ..ports.llm import LLM
from ..prompts.templates import ORCHESTRATION_PROMPT
from ..schemas.models import Plan, State
from ..schemas.node_io import OrchestratorInput, OrchestratorOutput
from ..services.logging_service import logger


class OrchestratorNode:
    def __init__(self, llm: LLM):
        self.llm = llm

    async def __call__(self, state: State) -> dict:
        logger.info("--- ORCHESTRATOR NODE START ---")
        payload = OrchestratorInput.model_validate(state)
        planner = self.llm.with_structured_output(Plan)
        evidence = payload.evidence
        mode = payload.mode
        requested_tone = payload.user_tone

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
                        f"Topic: {payload.topic}\n"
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
        output = OrchestratorOutput(plan=plan, thought=plan.reasoning)
        return {"plan": output.plan, "thought": output.thought}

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
