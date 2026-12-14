"""Reducer subgraph nodes, split by responsibility."""

from __future__ import annotations

from ...ports.ids import IdGenerator
from ...ports.llm import LLM
from ...schemas.models import State
from ...settings import Settings, get_settings
from .decide_images import DecideImages
from .finalize_seo import FinalizeSeo
from .generate_image import GenerateImage, ImageWorkerNode
from .merge_content import MergeContent


class ReducerNode:
    """Facade that keeps the LangGraph wiring stable."""

    def __init__(
        self,
        llm: LLM,
        ids: IdGenerator,
        *,
        settings: Settings | None = None,
    ) -> None:
        self.llm = llm
        self.ids = ids
        self.settings = settings or get_settings()
        self.merge = MergeContent()
        self.decide = DecideImages(llm, ids, settings=self.settings)
        self.finalize = FinalizeSeo(llm, settings=self.settings)

    async def merge_content(self, state: State) -> dict:
        return await self.merge(state)

    async def decide_images(self, state: State) -> dict:
        return await self.decide(state)

    def fanout_images(self, state: State):
        return self.decide.fanout(state)

    async def finalize_blog(self, state: State) -> dict:
        return await self.finalize(state)


__all__ = [
    "DecideImages",
    "FinalizeSeo",
    "GenerateImage",
    "ImageWorkerNode",
    "MergeContent",
    "ReducerNode",
]
