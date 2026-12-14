"""Language-model port used by graph nodes and application services."""

from __future__ import annotations

from typing import Any, Protocol, Sequence

from pydantic import BaseModel


class LLMResponse(Protocol):
    content: str


class StructuredOutput(Protocol):
    async def ainvoke(self, messages: Sequence[Any]) -> Any: ...


class LLM(Protocol):
    async def ainvoke(self, messages: Sequence[Any]) -> LLMResponse: ...

    def with_structured_output(
        self,
        schema: type[BaseModel],
    ) -> StructuredOutput: ...
