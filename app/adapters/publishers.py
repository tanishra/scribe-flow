"""HTTP publisher adapters for Dev.to, Hashnode, Medium, and LinkedIn."""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any, Callable

import httpx

from ..domain.publishing_renderers import (
    render_devto_payload,
    render_hashnode_variables,
    render_medium_payload,
)
from ..ports.publishers import (
    PublicationRequest,
    PublisherError,
    RefreshedCredential,
)
from ..services.logging_service import logger
from ..settings import Settings, get_settings
from ..utils.time import utcnow
from .linkedin import LinkedInAPI

ClientFactory = Callable[[], Any]


class BasePublisher:
    async def validate(self, request: PublicationRequest) -> bool:
        return bool(request.secret)

    async def refresh(
        self,
        request: PublicationRequest,
    ) -> RefreshedCredential | None:
        return None


class DevToPublisher(BasePublisher):
    def __init__(self, client_factory: ClientFactory = httpx.AsyncClient) -> None:
        self._client_factory = client_factory

    async def publish(self, request: PublicationRequest) -> str:
        payload = render_devto_payload(request)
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


class HashnodePublisher(BasePublisher):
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
        cover_image_url = None
        match = re.search(
            r"!\[.*?\]\((http[s]?://[^\s)]+)\)",
            request.content,
        )
        if match:
            cover_image_url = match.group(1)
        try:
            variables = render_hashnode_variables(
                request,
                cover_image_url=cover_image_url,
            )
        except ValueError as exc:
            raise PublisherError(str(exc), status_code=400) from exc

        async with self._client_factory() as client:
            response = await client.post(
                "https://gql.hashnode.com/",
                json={"query": self._QUERY, "variables": variables},
                headers={
                    "Authorization": request.secret,
                    "Content-Type": "application/json",
                },
            )
            if response.status_code >= 400:
                raise PublisherError(
                    f"Hashnode Error: {response.text}",
                    status_code=response.status_code,
                )
            try:
                data = response.json()
            except ValueError as exc:
                raise PublisherError(
                    "Hashnode returned an invalid response."
                ) from exc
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


class MediumPublisher(BasePublisher):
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
                json=render_medium_payload(request, user_id=user_id),
            )
            if response.status_code not in (200, 201):
                raise PublisherError(
                    f"Medium Error: {response.text}",
                    status_code=response.status_code,
                )
            return response.json()["data"]["url"]


class LinkedInPublisher(BasePublisher):
    def __init__(
        self,
        api: LinkedInAPI,
        settings: Settings | None = None,
    ) -> None:
        self.api = api
        self.settings = settings or get_settings()

    async def validate(self, request: PublicationRequest) -> bool:
        return bool(request.secret and request.config.get("urn"))

    async def refresh(
        self,
        request: PublicationRequest,
    ) -> RefreshedCredential | None:
        if (
            not request.refresh_token
            or not self.settings.linkedin_client_id
            or not self.settings.linkedin_client_secret
        ):
            return None
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                "https://www.linkedin.com/oauth/v2/accessToken",
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": request.refresh_token,
                    "client_id": self.settings.linkedin_client_id,
                    "client_secret": self.settings.linkedin_client_secret,
                },
            )
        if response.status_code != 200:
            logger.warning(
                "LinkedIn token refresh failed (%s): %s",
                response.status_code,
                response.text,
            )
            return None
        payload = response.json()
        expires_in = int(payload.get("expires_in") or 0)
        return RefreshedCredential(
            secret=payload["access_token"],
            refresh_token=payload.get("refresh_token") or request.refresh_token,
            expires_at=(
                utcnow() + timedelta(seconds=expires_in)
                if expires_in
                else None
            ),
        )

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
