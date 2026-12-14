"""HTTP URL liveness adapter used by the citation audit."""

from __future__ import annotations

import httpx


async def default_url_checker(url: str, timeout: float) -> bool:
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=timeout,
        ) as client:
            response = await client.head(url)
            if response.status_code >= 400:
                response = await client.get(url)
            return 200 <= response.status_code < 400
    except Exception:
        return False
