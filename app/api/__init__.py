"""FastAPI application package.

Import ``app.api.app`` for the application instance or ``app.api.runtime`` for
process-local task state.
"""

from __future__ import annotations

from ..settings import get_settings
from . import runtime
from .app import app, create_app
from .runtime import generation_semaphore, running_tasks

settings = get_settings()

__all__ = [
    "app",
    "create_app",
    "generation_semaphore",
    "running_tasks",
    "runtime",
    "settings",
]
