"""Gunicorn Uvicorn worker with access logging left to the JSON middleware."""

from __future__ import annotations

from uvicorn.workers import UvicornWorker


class NoAccessLogUvicornWorker(UvicornWorker):
    CONFIG_KWARGS = {
        **UvicornWorker.CONFIG_KWARGS,
        "access_log": False,
    }
