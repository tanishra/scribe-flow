"""Run the real graph with deterministic adapters."""

from __future__ import annotations

import time
from uuid import uuid4

from app.container import build_container
from app.services.generation_service import execute_generation
from app.settings import get_settings
from evals.fakes import EvalEventBus, EvalIds, EvalImageGenerator, EvalLLM, EvalSearch


def build_eval_container(case):
    settings = get_settings().model_copy(
        update={
            "enable_editor_pass": True,
            "enable_url_liveness_check": False,
            "enable_model_ab": False,
            "enable_react_research": False,
            "use_durable_jobs": False,
        }
    )
    container = build_container(settings)
    container.llm = EvalLLM(case)
    container.search = EvalSearch(case)
    container.image_generator = EvalImageGenerator()
    container.ids = EvalIds()
    container.events = EvalEventBus()
    return container


async def run_case(case):
    container = build_eval_container(case)
    job_id = f"eval-{case.id}-{uuid4().hex[:8]}"
    started = time.perf_counter()
    output = await execute_generation(
        job_id,
        case.topic,
        case.tone,
        user_id=0,
        container=container,
    )
    output.latency_ms = int((time.perf_counter() - started) * 1000)
    output.variant = "control"
    return output, output.latency_ms
