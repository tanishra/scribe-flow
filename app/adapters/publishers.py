"""HTTP publisher adapters for Dev.to, Hashnode, Medium, and LinkedIn."""

from __future__ import annotations

import re
from typing import Any, Callable

import httpx

from ..ports.publishers import PublicationRequest, PublisherError
from ..services.logging_service import logger
from ..utils.hashnode_slug import slugify_hashnode
from .linkedin import LinkedInAPI

ClientFactory = Callable[[], Any]


def _tags(raw: str, fallback: str = "ai, automation") -> list[str]:
    values = [item.strip() for item in (raw or fallback).split(",")]
    cleaned: list[str] = []
    for value in values:
        slug = "".join(character for character in value.lower() if character.isalnum())
        if slug and len(slug) >= 2:
            cleaned.append(slug[:20])
    return cleaned


class DevToPublisher:
    def __init__(self, client_factory: ClientFactory = httpx.AsyncClient) -> None:
        self._client_factory = client_factory

    async def publish(self, request: PublicationRequest) -> str:
        payload = {
            "article": {
                "title": request.title,
                "published": True,
                "body_markdown": request.content,
                "description": request.description,
                "tags": _tags(request.keywords)[:4],
                "canonical_url": request.canonical_url,
            }
        }
        headers = {
            "api-key": request.secret,
            "Content-Type": "application/json",
        }
        async with self._client_factory() as client:
            if request.existing_url:
                article_id = request.existing_url.split("-")[-1]
                response = await client.put(
                    f"https://dev.to/api/articles/{article_id}",
                    json=payload,
                    headers=headers,
                )
            else:
                response = await client.post(
                    "https://dev.to/api/articles",
                    json=payload,
                    headers=headers,
                )
            if response.status_code not in (200, 201):
                raise PublisherError(
                    f"Dev.to Error: {response.text}",
                    status_code=response.status_code,
                )
            url = response.json().get("url")
            if not url:
                raise PublisherError("Dev.to did not return an article URL.")
            return url


class HashnodePublisher:
    _QUERY = """
    mutation PublishPost($input: PublishPostInput!) {
      publishPost(input: $input) {
        post {
          url
          id
        }
      }
    }
    """

    def __init__(self, client_factory: ClientFactory = httpx.AsyncClient) -> None:
        self._client_factory = client_factory

    async def publish(self, request: PublicationRequest) -> str:
        publication_id = request.config.get("publication_id")
        if not publication_id:
            raise PublisherError(
                "Hashnode Publication ID is missing.",
                status_code=400,
            )

        cover_image_url = None
        match = re.search(
            r"!\[.*?\]\((http[s]?://.*?/api/v1/assets/.*?)\)",
            request.content,
        )
        if match:
            cover_image_url = match.group(1)

        tags = []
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

        async with self._client_factory() as client:
            response = await client.post(
                "https://gql.hashnode.com/",
                json={"query": self._QUERY, "variables": variables},
                headers={
                    "Authorization": request.secret,
                    "Content-Type": "application/json",
                },
            )
            data = response.json()
            if data.get("errors"):
                errors = data["errors"]
                message = errors[0].get("message", "Unknown Hashnode error.")
                raise PublisherError(
                    f"Hashnode Error: {message}",
                    status_code=400,
                )
            try:
                return data["data"]["publishPost"]["post"]["url"]
            except (KeyError, TypeError) as exc:
                logger.error("Unexpected Hashnode response: %s", data)
                raise PublisherError(
                    "Hashnode did not return a post URL."
                ) from exc


class MediumPublisher:
    def __init__(self, client_factory: ClientFactory = httpx.AsyncClient) -> None:
        self._client_factory = client_factory

    async def publish(self, request: PublicationRequest) -> str:
        headers = {
            "Authorization": f"Bearer {request.secret}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        async with self._client_factory() as client:
            me = await client.get("https://api.medium.com/v1/me", headers=headers)
            if me.status_code != 200:
                raise PublisherError(
                    f"Medium Auth Error: {me.text}",
                    status_code=me.status_code,
                )
            user_id = me.json()["data"]["id"]
            response = await client.post(
                f"https://api.medium.com/v1/users/{user_id}/posts",
                headers=headers,
                json={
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
                },
            )
            if response.status_code not in (200, 201):
                raise PublisherError(
                    f"Medium Error: {response.text}",
                    status_code=response.status_code,
                )
            return response.json()["data"]["url"]


class LinkedInPublisher:
    def __init__(self, api: LinkedInAPI) -> None:
        self.api = api

    async def publish(self, request: PublicationRequest) -> str:
        urn = request.config.get("urn")
        if not urn:
            raise PublisherError(
                "LinkedIn Person ID is missing. Save it in your profile.",
                status_code=400,
            )
        try:
            result = await self.api.publish_post(
                request.secret,
                urn,
                request.content,
                request.canonical_url,
                request.title,
            )
        except Exception as exc:
            raise PublisherError(str(exc)) from exc
        return f"https://www.linkedin.com/feed/update/{result['urn']}"
