"""Compatibility constants loaded from the versioned prompt registry.

New code should use ``app.prompts.registry.prompt_registry`` directly.
"""

from .registry import prompt_registry

ROUTER_SYSTEM = prompt_registry.get("router").template
RESEARCH_SYSTEM = prompt_registry.get("researcher").template
ORCHESTRATION_PROMPT = prompt_registry.get("orchestrator").template
WORKER_PROMPT = prompt_registry.get("worker").template
DECIDE_IMAGES_SYSTEM = prompt_registry.get("decide_images").template
EDITOR_SYSTEM = prompt_registry.get("editor").template
SEO_SYSTEM = prompt_registry.get("seo").template
