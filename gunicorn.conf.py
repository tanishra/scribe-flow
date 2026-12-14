"""Gunicorn configuration for the API container."""

from __future__ import annotations

import os

bind = "0.0.0.0:8000"
worker_class = "app.uvicorn_worker.NoAccessLogUvicornWorker"
workers = int(os.environ.get("WEB_CONCURRENCY", "1"))
accesslog = None
graceful_timeout = 30


def child_exit(server, worker):
    del server
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        from prometheus_client import multiprocess

        multiprocess.mark_process_dead(worker.pid)
