import asyncio
import os

from .container import Container, get_container
from .domain.budgets import bind_budget, reset_budget
from .domain.llm_roles import bind_variant, reset_variant
from .domain.usage import bind_usage, reset_usage
from .graph.checkpoint import get_checkpointer, thread_config
from .graph.workflow import create_workflow
from .services import usage_service
from .services.experiment_service import ExperimentService
from .services.logging_service import logger
from .settings import Settings


def configure_langsmith(settings: Settings) -> None:
    """Make optional LangSmith settings visible to LangChain's env loader."""
    os.environ["LANGSMITH_TRACING"] = "true" if settings.langsmith_tracing else "false"
    if settings.langsmith_api_key:
        os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key
    os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project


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
    resume: bool = False,
    approval: dict | bool | None = None,
) -> dict:
    """Run the LangGraph workflow and return its final state.

    Progress is emitted explicitly by the graph nodes through the event port;
    LangChain chain lifecycle events are no longer mapped to UI events.
    """
    logger.info("==================================================")
    logger.info("       BLOG WRITER - STARTING WORKFLOW        ")
    logger.info("==================================================")

    resolved = container or get_container()
    configure_langsmith(resolved.settings)
    checkpointer = await get_checkpointer(resolved.settings)
    app = create_workflow(resolved, checkpointer)
    config = thread_config(job_id)
    graph_input = _initial_state(topic, tone, user_id, job_id)
    if approval is not None:
        from langgraph.types import Command

        graph_input = Command(resume=approval)
    elif resume:
        snapshot = await app.aget_state(config)
        if snapshot and snapshot.values:
            graph_input = None

    budget_tokens = bind_budget(
        token_limit=resolved.settings.job_token_budget,
        cost_limit_usd=resolved.settings.job_cost_budget_usd,
        node_token_limit=resolved.settings.node_token_budget,
    )
    variant = ExperimentService(resolved.settings).assign(job_id)
    variant_token = bind_variant(variant)
    usage_token = bind_usage(
        job_id,
        user_id,
        usage_service.record,
        variant=variant,
        plan=usage_service.plan_for_user(user_id),
    )
    try:
        final_state = await app.ainvoke(graph_input, config)
    finally:
        reset_usage(usage_token)
        reset_variant(variant_token)
        reset_budget(budget_tokens)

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
