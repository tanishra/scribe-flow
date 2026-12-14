import asyncio

from .container import Container, get_container
from .graph.workflow import create_workflow
from .services.logging_service import logger


def _initial_state(
    topic: str,
    tone: str,
    user_id: int,
    job_id: str,
) -> dict:
    return {
        "topic": topic,
        "user_id": user_id,
        "job_id": job_id,
        "plan": None,
        "sections": [],
        "image_specs": [],
        "image_results": [],
        "user_tone": tone,
    }


async def run_workflow(
    topic: str,
    tone: str = "Professional",
    user_id: int = 0,
    job_id: str = "local",
    *,
    container: Container | None = None,
) -> dict:
    """Run the LangGraph workflow and return its final state.

    Progress is emitted explicitly by the graph nodes through the event port;
    LangChain chain lifecycle events are no longer mapped to UI events.
    """
    logger.info("==================================================")
    logger.info("       BLOG WRITER - STARTING WORKFLOW        ")
    logger.info("==================================================")

    resolved = container or get_container()
    app = create_workflow(resolved)
    final_state = await app.ainvoke(
        _initial_state(topic, tone, user_id, job_id)
    )

    logger.info(
        "Final state captured with %s evidence items.",
        len(final_state.get("evidence", [])),
    )
    logger.info("==================================================")
    logger.info("    BLOG WRITER - COMPLETED SUCCESSFULLY      ")
    logger.info("==================================================")
    return final_state


async def run(
    topic: str,
    tone: str = "Professional",
    user_id: int = 0,
    job_id: str = "local",
):
    """Convenience entry point for local CLI execution."""
    try:
        final_state = await run_workflow(topic, tone, user_id, job_id)
        return {
            "plan": final_state.get("plan"),
            "evidence": final_state.get("evidence", []),
            "image_specs": final_state.get("image_specs", []),
            "seo": final_state.get("seo", {}),
            "final": final_state.get("final"),
        }
    except Exception as exc:
        logger.error("Workflow execution failed: %s", exc, exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(run("The Future of AI in 2025", tone="Witty"))
