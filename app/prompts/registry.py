"""Versioned prompt registry.

Prompts live in ``app/prompts/versions/<version>/`` as plain Markdown files so
they can be reviewed and diffed independently from Python code.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..settings import get_settings

_PROMPT_DIR = Path(__file__).resolve().parent / "versions"

_REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "router": ("reasoning", "needs_research", "mode", "queries"),
    "researcher": ("reasoning", "evidence"),
    "orchestrator": (
        "blog_title",
        "reasoning",
        "audience",
        "tone",
        "blog_kind",
        "tasks",
    ),
    "worker": (
        "title",
        "goal",
        "target_words",
        "bullets",
        "requires_research",
        "requires_citation",
        "requires_code",
    ),
    "decide_images": (
        "task_id",
        "placeholder",
        "filename",
        "alt",
        "caption",
        "prompt",
    ),
    "editor": (
        "content",
        "notes",
    ),
    "seo": (
        "meta_description",
        "keywords",
        "slug",
        "keyword_clusters",
    ),
}


@dataclass(frozen=True)
class PromptSpec:
    name: str
    version: str
    path: Path
    template: str
    required_fields: tuple[str, ...]


class PromptRegistry:
    def __init__(self, version: str) -> None:
        self.version = version
        self._directory = _PROMPT_DIR / version
        if not self._directory.is_dir():
            raise ValueError(f"Unknown prompt version: {version}")

    def get(self, name: str) -> PromptSpec:
        path = self._directory / f"{name}.md"
        if not path.exists():
            raise KeyError(f"Prompt '{name}' does not exist in {self.version}.")
        return PromptSpec(
            name=name,
            version=self.version,
            path=path,
            template=path.read_text(encoding="utf-8"),
            required_fields=_REQUIRED_FIELDS.get(name, ()),
        )

    def all(self) -> list[PromptSpec]:
        return [
            self.get(path.stem)
            for path in sorted(self._directory.glob("*.md"))
        ]

    @staticmethod
    def versions() -> list[str]:
        if not _PROMPT_DIR.exists():
            return []
        return sorted(
            path.name for path in _PROMPT_DIR.iterdir() if path.is_dir()
        )


prompt_registry = PromptRegistry(get_settings().prompt_version)
