"""LLM adapter that falls back to a secondary model on provider errors."""

from __future__ import annotations

from typing import Any, Sequence

from pydantic import BaseModel

from ..domain.budgets import BudgetExceeded
from ..ports.llm import LLM, LLMResponse
from ..services.logging_service import logger


class _FallbackStructured:
    def __init__(self, primary: Any, fallback: Any) -> None:
        self.primary = primary
        self.fallback = fallback

    async def ainvoke(self, messages: Sequence[Any]) -> Any:
        try:
            return await self.primary.ainvoke(messages)
        except BudgetExceeded:
            raise
        except Exception as exc:
            logger.warning(
                "Structured primary model failed; using fallback: %s",
                exc,
            )
            return await self.fallback.ainvoke(messages)


class FallbackLLM:
    def __init__(self, primary: LLM, fallback: LLM) -> None:
        self.primary = primary
        self.fallback = fallback

    async def ainvoke(self, messages: Sequence[Any]) -> LLMResponse:
        try:
            return await self.primary.ainvoke(messages)
        except BudgetExceeded:
            raise
        except Exception as exc:
            logger.warning("Primary model failed; using fallback: %s", exc)
            return await self.fallback.ainvoke(messages)

    def with_structured_output(self, schema: type[BaseModel]) -> Any:
        return _FallbackStructured(
            self.primary.with_structured_output(schema),
            self.fallback.with_structured_output(schema),
        )
