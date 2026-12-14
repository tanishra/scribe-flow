"""Per-platform payload renderers for publishing adapters."""

from __future__ import annotations

import re
from typing import Any

from ..ports.publishers import PublicationRequest
from ..utils.hashnode_slug import slugify_hashnode


def render_tags(
    keywords: str,
    *,
    fallback: str = "ai, automation",
    limit: int = 4,
) -> list[str]:
    values = [item.strip() for item in (keywords or fallback).split(",")]
    tags: list[str] = []
    for value in values:
        slug = "".join(
            character for character in value.lower() if character.isalnum()
        )
        if slug and len(slug) >= 2:
            tags.append(slug[:20])
    return tags[:limit]


def render_devto_payload(request: PublicationRequest) -> dict[str, Any]:
    return {
        "article": {
            "title": request.title,
            "published": True,
            "body_markdown": request.content,
            "description": request.description,
            "tags": render_tags(request.keywords),
            "canonical_url": request.canonical_url,
        }
    }


def render_hashnode_variables(
    request: PublicationRequest,
    *,
    cover_image_url: str | None,
) -> dict[str, Any]:
    publication_id = request.config.get("publication_id")
    if not publication_id:
        raise ValueError("Hashnode Publication ID is missing.")
    tags: list[dict[str, str]] = []
    for item in (request.keywords or "ai").split(","):
        slug = "".join(
            character for character in item.lower() if character.isalnum()
        )
        if slug and len(slug) >= 2:
            tags.append({"slug": slug[:20], "name": item.strip()[:50]})
    if not tags:
        tags = [{"slug": "ai", "name": "AI"}]
    variables: dict[str, Any] = {
        "input": {
            "title": request.title,
            "slug": slugify_hashnode(request.title),
            "contentMarkdown": request.content,
            "publicationId": publication_id,
            "tags": tags[:5],
            "metaTags": {
                "description": request.description[:150],
                "title": request.title[:70],
            },
            "originalArticleURL": request.canonical_url,
        }
    }
    if cover_image_url:
        variables["input"]["coverImageOptions"] = {
            "coverImageURL": cover_image_url
        }
    return variables


def render_medium_payload(
    request: PublicationRequest,
    *,
    user_id: str,
) -> dict[str, Any]:
    return {
        "title": request.title,
        "contentFormat": "markdown",
        "content": request.content,
        "canonicalUrl": request.canonical_url,
        "tags": [
            re.sub(r"[^a-zA-Z0-9 ]", "", tag)[:25]
            for tag in request.keywords.split(",")
            if len(tag.strip()) > 1
        ][:5],
        "publishStatus": "public",
    }
