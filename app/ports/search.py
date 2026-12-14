"""Web-search port for the research node."""

from __future__ import annotations

from typing import Any, Protocol


class Search(Protocol):
    async def search(
        self,
        query: str,
        max_results: int = 5,
    ) -> list[dict[str, Any]]: ...
