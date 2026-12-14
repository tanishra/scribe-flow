"""Tavily adapter for the search port."""

from __future__ import annotations

from typing import Any

from ..services.logging_service import logger


class TavilySearch:
    async def search(
        self,
        query: str,
        max_results: int = 5,
    ) -> list[dict[str, Any]]:
        from langchain_community.tools.tavily_search import TavilySearchResults

        logger.info("Initiating search for query: '%s'", query)
        try:
            tool = TavilySearchResults(max_results=max_results)
            results = await tool.ainvoke({"query": query})
            logger.debug(
                "Search successful. Found %s results.",
                len(results) if results else 0,
            )
        except Exception as exc:
            logger.error("Search failed for query '%s': %s", query, exc)
            return []

        normalized: list[dict[str, Any]] = []
        for result in results or []:
            normalized.append(
                {
                    "title": result.get("title") or "",
                    "url": result.get("url") or "",
                    "snippet": result.get("content")
                    or result.get("snippet")
                    or "",
                    "published_at": result.get("published_date")
                    or result.get("published_at"),
                    "source": result.get("source"),
                }
            )
        return normalized
