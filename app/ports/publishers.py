"""Publisher port for external blog platforms."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class PublisherError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class PublicationRequest:
    secret: str
    title: str
    content: str
    canonical_url: str
    description: str = ""
    keywords: str = ""
    existing_url: str | None = None
    config: dict[str, str] = field(default_factory=dict)


class Publisher(Protocol):
    async def publish(self, request: PublicationRequest) -> str: ...


class PublisherRegistry:
    def __init__(self, publishers: dict[str, Publisher]) -> None:
        self._publishers = publishers

    def get(self, provider: str) -> Publisher:
        try:
            return self._publishers[provider]
        except KeyError as exc:
            raise PublisherError(
                f"Unknown publisher: {provider}",
                status_code=400,
            ) from exc

    def __getitem__(self, provider: str) -> Publisher:
        return self.get(provider)
