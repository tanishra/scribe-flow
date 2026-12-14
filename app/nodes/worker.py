from langchain_core.messages import HumanMessage, SystemMessage

from ..domain.llm_roles import llm_role
from ..ports.events import emit_event
from ..ports.llm import LLM
from ..prompts.style import STYLE_GUIDE, TERMINOLOGY
from ..prompts.templates import WORKER_PROMPT
from ..schemas.node_io import WorkerInput, WorkerOutput
from ..services.logging_service import logger


class WorkerNode:
    def __init__(self, llm: LLM):
        self.llm = llm

    async def __call__(self, payload: dict) -> dict:
        data = WorkerInput.model_validate(payload)
        task = data.task
        plan = data.plan
        evidence = data.evidence
        topic = data.topic
        mode = data.mode
        previous_ending = data.previous_ending
        next_goal = data.next_goal

        logger.info(f"--- WORKER NODE START (Task ID: {task.id}) ---")
        logger.info(f"Writing section: '{task.title}' for topic: {topic}")
        await emit_event(
            "stage_started",
            {
                "stage": "writing",
                "task_id": task.id,
                "title": task.title,
                "message": f"Writer is drafting: {task.title}",
            },
        )

        bullets_text = "- " + "- ".join(task.bullets)

        evidence_text = ""
        if evidence:
            evidence_text = "".join(
                f"- {e.title} | {e.url} | {e.published_at or 'date:unknown'}".strip()
                for e in evidence[:20]
            )

        try:
            with llm_role("writer"):
                res = await self.llm.ainvoke(
                    [
                        SystemMessage(content=WORKER_PROMPT),
                        HumanMessage(
                            content=(
                                f"Blog title: {plan.blog_title}\n"
                                f"Audience: {plan.audience}\n"
                                f"Tone: {plan.tone}\n"
                                f"Blog kind: {plan.blog_kind}\n"
                                f"Constraints: {plan.constraints}\n"
                                f"Topic: {topic}\n"
                                f"Mode: {mode}\n"
                                f"Section type: {task.section_type}\n"
                                f"Section title: {task.title}\n"
                                f"Goal: {task.goal}\n"
                                f"Target words: {task.target_words}\n"
                                f"Tags: {task.tags}\n"
                                f"requires_research: {task.requires_research}\n"
                                f"requires_citation: {task.requires_citation}\n"
                                f"requires_code: {task.requires_code}\n"
                                f"Previous section ending (fix the transition; do not repeat it):\n"
                                f"{previous_ending or '(none)'}\n"
                                f"Next section goal (set it up, do not write it):\n"
                                f"{next_goal or '(none)'}\n"
                                f"Style guide:\n{STYLE_GUIDE}\n"
                                f"Terminology:\n{TERMINOLOGY}\n"
                                f"Bullets:\n{bullets_text}\n"
                                f"Evidence (ONLY use these URLs when citing):\n{evidence_text}"
                            )
                        ),
                    ]
                )
            section_md = res.content.strip()
            logger.info(f"Successfully wrote section: '{task.title}' ({len(section_md)} chars)")
            await emit_event(
                "section_completed",
                {
                    "task_id": task.id,
                    "title": task.title,
                    "characters": len(section_md),
                    "message": f"Section completed: {task.title}",
                },
            )
        except Exception as e:
            logger.error(f"Worker failed for section '{task.title}': {e}")
            raise

        return WorkerOutput(sections=[(task.id, section_md)]).model_dump()
