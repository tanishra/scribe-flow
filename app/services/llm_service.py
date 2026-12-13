from langchain_openai import ChatOpenAI

from ..settings import get_settings
from .logging_service import logger

settings = get_settings()


def get_llm(model: str = "gpt-4o-mini") -> ChatOpenAI:
    logger.debug("Initializing ChatOpenAI with model: %s", model)
    api_key = settings.openai_api_key
    if not api_key:
        logger.error("OPENAI_API_KEY not found in environment variables.")
        raise RuntimeError("OPENAI_API_KEY is not set.")
    return ChatOpenAI(model=model, api_key=api_key)
