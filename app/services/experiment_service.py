"""Deterministic A/B assignment for prompt/model experiments."""

from __future__ import annotations

import hashlib

from ..settings import Settings, get_settings


class ExperimentService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def assign(self, key: str, experiment: str = "model_ab") -> str:
        if not self.settings.enable_model_ab:
            return "control"
        digest = hashlib.sha256(
            f"{experiment}:{key}".encode("utf-8")
        ).hexdigest()
        return "variant" if int(digest[:8], 16) % 100 < 50 else "control"
