"""OpenAI moderation adapter."""

from __future__ import annotations

from ..ports.moderation import ModerationResult
from ..services.logging_service import logger
from ..settings import Settings, get_settings


class OpenAIModeration:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def check(self, text: str) -> ModerationResult:
        if not text.strip() or not self.settings.openai_api_key:
            return ModerationResult(flagged=False, provider="disabled")
        if (
            self.settings.openai_base_url
            and "api.openai.com" not in self.settings.openai_base_url
        ):
            # The moderation endpoint is OpenAI-specific. Do not send the
            # configured key to a different provider just to fail the call.
            return ModerationResult(flagged=False, provider="disabled")
        try:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(api_key=self.settings.openai_api_key)
            response = await client.moderations.create(
                model=self.settings.moderation_model,
                input=text[:20000],
            )
            result = response.results[0]
            scores = {
                key: float(value)
                for key, value in result.category_scores.model_dump().items()
            }
            return ModerationResult(
                flagged=bool(result.flagged),
                categories=scores,
                provider="openai",
            )
        except Exception as exc:
            logger.error("OpenAI moderation failed: %s", exc)
            return ModerationResult(
                flagged=False,
                categories={"provider_error": 1.0},
                provider="unavailable",
            )
