"""OpenAI adapter for the LLM port."""

from __future__ import annotations

import time
from typing import Any, Sequence

from pydantic import BaseModel

from ..domain.budgets import charge
from ..domain.llm_roles import current_llm_role, current_variant
from ..domain.usage import record_usage
from ..observability import metrics
from ..ports.llm import LLMResponse
from ..services.logging_service import logger
from ..settings import Settings, get_settings


class _StructuredOutput:
    def __init__(self, adapter: "OpenAILLM", schema: type[BaseModel]) -> None:
        self._adapter = adapter
        self._schema = schema

    async def ainvoke(self, messages: Sequence[Any]) -> Any:
        operation = current_llm_role()
        model = self._adapter.model_for_role(operation)
        metrics.record_llm_request("openai", model, operation)
        started = time.perf_counter()
        try:
            runnable = self._adapter._client().with_structured_output(
                self._schema,
                include_raw=True,
            )
            result = await runnable.ainvoke(messages)
            if not isinstance(result, dict):
                return result
            if result.get("parsing_error"):
                raise ValueError(
                    f"Structured output failed: {result['parsing_error']}"
                )
            self._adapter._charge_usage(result.get("raw"))
            return result.get("parsed")
        except Exception as exc:
            metrics.record_llm_error("openai", metrics.error_kind(exc))
            raise
        finally:
            metrics.observe_llm_latency(
                "openai",
                model,
                time.perf_counter() - started,
            )


class _Response:
    def __init__(self, content: str) -> None:
        self.content = content


class OpenAILLM:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        model: str | None = None,
        cheap_model: str | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model = model or self.settings.openai_model
        self.cheap_model = cheap_model or self.settings.openai_cheap_model
        self._instances: dict[str, Any] = {}

    def model_for_role(self, role: str) -> str:
        if (
            self.settings.enable_model_ab
            and self.settings.openai_ab_model
            and role in {"writer", "editor"}
            and current_variant() == "variant"
        ):
            return self.settings.openai_ab_model
        if role in {"router", "seo", "teaser", "outline"}:
            return self.cheap_model
        return self.model

    def _charge_usage(self, response: Any) -> None:
        usage = getattr(response, "usage_metadata", None) or {}
        if not isinstance(usage, dict):
            return
        operation = current_llm_role()
        input_tokens = int(usage.get("input_tokens") or 0)
        output_tokens = int(usage.get("output_tokens") or 0)
        total_tokens = int(
            usage.get("total_tokens") or input_tokens + output_tokens
        )
        cost = (
            input_tokens / 1000 * self.settings.llm_input_cost_per_1k
            + output_tokens / 1000 * self.settings.llm_output_cost_per_1k
        )
        # Each graph role gets its own node budget bucket. Previously every
        # call was charged to the shared default node "llm", which made the
        # per-node limit behave like a much smaller job-wide limit.
        charge(total_tokens, cost, node=operation)
        record_usage(
            provider="openai",
            model=self.model_for_role(operation),
            operation=operation,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=cost,
        )

    def _client(self) -> Any:
        model = self.model_for_role(current_llm_role())
        if model in self._instances:
            return self._instances[model]
        api_key = self.settings.openai_api_key
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set.")
        from langchain_openai import ChatOpenAI

        logger.debug("Initializing ChatOpenAI with model: %s", model)
        client_kwargs: dict[str, Any] = {"model": model, "api_key": api_key}
        if self.settings.openai_base_url:
            client_kwargs["base_url"] = self.settings.openai_base_url
        self._instances[model] = ChatOpenAI(**client_kwargs)
        return self._instances[model]

    async def ainvoke(self, messages: Sequence[Any]) -> LLMResponse:
        operation = current_llm_role()
        model = self.model_for_role(operation)
        metrics.record_llm_request("openai", model, operation)
        started = time.perf_counter()
        try:
            response = await self._client().ainvoke(messages)
            self._charge_usage(response)
            return _Response(str(response.content))
        except Exception as exc:
            metrics.record_llm_error("openai", metrics.error_kind(exc))
            raise
        finally:
            metrics.observe_llm_latency(
                "openai",
                model,
                time.perf_counter() - started,
            )

    def with_structured_output(
        self,
        schema: type[BaseModel],
    ) -> _StructuredOutput:
        return _StructuredOutput(self, schema)
