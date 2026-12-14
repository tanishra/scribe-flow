"""OpenAI adapter for the LLM port."""

from __future__ import annotations

from typing import Any, Sequence

from pydantic import BaseModel

from ..domain.budgets import charge
from ..ports.llm import LLMResponse
from ..services.logging_service import logger
from ..settings import Settings, get_settings


class _StructuredOutput:
    def __init__(self, adapter: "OpenAILLM", schema: type[BaseModel]) -> None:
        self._adapter = adapter
        self._schema = schema

    async def ainvoke(self, messages: Sequence[Any]) -> Any:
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


class _Response:
    def __init__(self, content: str) -> None:
        self.content = content


class OpenAILLM:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        model: str | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model = model or self.settings.openai_model
        self._instance: Any = None

    def _charge_usage(self, response: Any) -> None:
        usage = getattr(response, "usage_metadata", None) or {}
        if not isinstance(usage, dict):
            return
        input_tokens = int(usage.get("input_tokens") or 0)
        output_tokens = int(usage.get("output_tokens") or 0)
        total_tokens = int(
            usage.get("total_tokens") or input_tokens + output_tokens
        )
        cost = (
            input_tokens / 1000 * self.settings.llm_input_cost_per_1k
            + output_tokens / 1000 * self.settings.llm_output_cost_per_1k
        )
        charge(total_tokens, cost)

    def _client(self) -> Any:
        if self._instance is not None:
            return self._instance
        api_key = self.settings.openai_api_key
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set.")
        from langchain_openai import ChatOpenAI

        logger.debug("Initializing ChatOpenAI with model: %s", self.model)
        self._instance = ChatOpenAI(model=self.model, api_key=api_key)
        return self._instance

    async def ainvoke(self, messages: Sequence[Any]) -> LLMResponse:
        response = await self._client().ainvoke(messages)
        self._charge_usage(response)
        return _Response(str(response.content))

    def with_structured_output(
        self,
        schema: type[BaseModel],
    ) -> _StructuredOutput:
        return _StructuredOutput(self, schema)
