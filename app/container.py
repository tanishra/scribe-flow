"""Composition root.

Concrete adapters are constructed here and injected into nodes and services.
Nothing else in the application should instantiate an SDK client directly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .adapters.clock import SystemClock
from .adapters.events_postgres import event_bus
from .adapters.fallback_llm import FallbackLLM
from .adapters.gemini_image import GeminiImageGenerator
from .adapters.ids import UuidGenerator
from .adapters.kms_store import KMSStore
from .adapters.linkedin import LinkedInAPI
from .adapters.openai_llm import OpenAILLM
from .adapters.openai_moderation import OpenAIModeration
from .adapters.publishers import (
    DevToPublisher,
    HashnodePublisher,
    LinkedInPublisher,
    MediumPublisher,
)
from .adapters.razorpay_gateway import RazorpayGateway
from .adapters.redis_queue import RedisQueue
from .adapters.tavily_search import TavilySearch
from .adapters.url_checker import default_url_checker
from .ports.clock import Clock
from .ports.credentials import SecretStore
from .ports.events import EventBus
from .ports.ids import IdGenerator
from .ports.images import ImageGenerator
from .ports.llm import LLM
from .ports.payments import PaymentGateway
from .ports.publishers import PublisherRegistry
from .ports.queue import Queue
from .ports.search import Search
from .services.moderation_service import ModerationService
from .settings import Settings, get_settings


@dataclass
class Container:
    settings: Settings
    clock: Clock
    ids: IdGenerator
    llm: LLM
    search: Search
    image_generator: ImageGenerator
    queue: Queue
    events: EventBus
    payments: PaymentGateway
    publishers: PublisherRegistry
    secret_store: SecretStore
    linkedin: LinkedInAPI
    url_checker: Any
    moderation: Any
    _storage: Any = field(default=None, repr=False)

    @property
    def storage(self) -> Any:
        from .adapters.storage_local import LocalStorageAdapter
        from .adapters.storage_s3 import S3StorageAdapter
        from .services import storage_service

        if storage_service._adapter_override is not None:
            return storage_service._adapter_override
        if self.settings.use_object_storage:
            if self._storage is None:
                self._storage = S3StorageAdapter(self.settings)
            return self._storage
        return LocalStorageAdapter(
            outputs_root=storage_service.OUTPUTS_ROOT,
            blog_root=storage_service.BLOG_ROOT,
            image_root=storage_service.IMAGE_ROOT,
            profile_root=storage_service.PROFILE_ROOT,
        )


_container: Optional[Container] = None


def build_container(settings: Settings | None = None) -> Container:
    resolved = settings or get_settings()
    linkedin_api = LinkedInAPI()
    container = Container(
        settings=resolved,
        clock=SystemClock(),
        ids=UuidGenerator(),
        llm=FallbackLLM(
            OpenAILLM(
                resolved,
                model=resolved.openai_model,
                cheap_model=resolved.openai_cheap_model,
            ),
            OpenAILLM(resolved, model=resolved.openai_fallback_model),
        ),
        search=TavilySearch(),
        image_generator=GeminiImageGenerator(resolved),
        queue=RedisQueue(),
        events=event_bus,
        payments=RazorpayGateway(resolved),
        publishers=PublisherRegistry(
            {
                "devto": DevToPublisher(),
                "hashnode": HashnodePublisher(),
                "medium": MediumPublisher(),
                "linkedin": LinkedInPublisher(linkedin_api, resolved),
            }
        ),
        secret_store=KMSStore(),
        linkedin=linkedin_api,
        url_checker=default_url_checker,
        moderation=ModerationService(OpenAIModeration(resolved)),
    )
    from .services import credential_service, payment_service

    payment_service.gateway = container.payments
    credential_service.secret_store = container.secret_store
    return container


def get_container() -> Container:
    global _container
    if _container is None:
        _container = build_container()
    return _container


def set_container(container: Container) -> None:
    """Replace the composition root in tests or alternate entry points."""
    global _container
    _container = container


def reset_container() -> None:
    global _container
    _container = None
