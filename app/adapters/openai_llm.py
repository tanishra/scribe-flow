"""OpenAI adapter for the LLM port."""

from __future__ import annotations

from typing import Any, Sequence

from pydantic import BaseModel

from ..ports.llm import LLMResponse
from ..services.logging_service import logger
from ..settings import Settings, get_settings


class _StructuredOutput:
    def __init__(self, adapter: "OpenAILLM", schema: type[BaseModel]) -> None:
        self._adapter = adapter
        self._schema = schema

    async def ainvoke(self, messages: Sequence[Any]) -> Any:
        runnable = self._adapter._client().with_structured_output(self._schema)
        return await runnable.ainvoke(messages)


class _Response:
    def __init__(self, content: str) -> None:
        self.content = content


class OpenAILLM:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        model: str = "gpt-4o-mini",
    ) -> None:
        self.settings = settings or get_settings()
        self.model = model
        self._instance: Any = None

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
        return _Response(str(response.content))

    def with_structured_output(
        self,
        schema: type[BaseModel],
    ) -> _StructuredOutput:
        return _StructuredOutput(self, schema)
