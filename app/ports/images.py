"""Image-generation port for the image worker."""

from __future__ import annotations

from typing import Protocol


class ImageGenerator(Protocol):
    async def generate(self, prompt: str) -> bytes: ...
