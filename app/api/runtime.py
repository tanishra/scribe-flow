"""Process-local runtime state and container lookup for HTTP adapters."""

from __future__ import annotations

import asyncio
from typing import Dict

generation_semaphore = asyncio.Semaphore(2)
running_tasks: Dict[str, asyncio.Task] = {}


def get_container():
    from ..container import get_container as _get_container

    return _get_container()
