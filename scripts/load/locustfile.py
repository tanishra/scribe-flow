"""Locust profiles for API health and generation load tests.

Examples:
    LOAD_TOKENS_FILE=load_tokens.json \
    LOAD_HOST=https://staging.example.com \
      locust -f scripts/load/locustfile.py GenerationUser \
      --headless -u 10 -r 5 -t 60s

    LOAD_HOST=http://localhost:8000 \
      locust -f scripts/load/locustfile.py HealthUser \
      --headless -u 100 -r 20 -t 30s
"""

from __future__ import annotations

import json
import os
from uuid import uuid4

from locust import HttpUser, between, task


class HealthUser(HttpUser):
    host = os.environ.get("LOAD_HOST", "http://localhost:8000")
    wait_time = between(0.2, 1.0)

    @task(5)
    def health(self) -> None:
        self.client.get("/healthz", name="/healthz")

    @task(1)
    def ready(self) -> None:
        self.client.get("/readyz", name="/readyz")


class GenerationUser(HttpUser):
    host = os.environ.get("LOAD_HOST", "http://localhost:8000")
    wait_time = between(2.0, 5.0)

    def on_start(self) -> None:
        path = os.environ.get("LOAD_TOKENS_FILE", "load_tokens.json")
        with open(path, encoding="utf-8") as handle:
            tokens = json.load(handle)
        slot = abs(hash(self.environment.runner.user_classes[0].__name__ + str(id(self))))
        record = tokens[slot % len(tokens)]
        self.token = str(record["token"])
        self.headers = {"Authorization": f"Bearer {self.token}"}
        self.job_id: str | None = None
        self.topic = os.environ.get("LOAD_TOPIC", "Load test article")

    @task(1)
    def create_job(self) -> None:
        response = self.client.post(
            "/api/v1/generate",
            json={"topic": self.topic, "tone": "Professional"},
            headers={
                **self.headers,
                "Idempotency-Key": f"load-{uuid4().hex}",
            },
            name="/api/v1/generate",
        )
        if response.status_code in {200, 202}:
            self.job_id = response.json().get("job_id")

    @task(4)
    def poll_status(self) -> None:
        if not self.job_id:
            return
        self.client.get(
            f"/api/v1/status/{self.job_id}",
            headers=self.headers,
            name="/api/v1/status/[job]",
        )
