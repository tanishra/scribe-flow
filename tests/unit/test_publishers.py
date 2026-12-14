from types import SimpleNamespace

import pytest

from app.adapters.publishers import (
    DevToPublisher,
    HashnodePublisher,
    LinkedInPublisher,
    MediumPublisher,
)
from app.ports.publishers import PublicationRequest, PublisherError


class FakeResponse:
    def __init__(self, status_code=200, data=None, text=""):
        self.status_code = status_code
        self._data = data or {}
        self.text = text

    def json(self):
        return self._data


class FakeHTTPClient:
    def __init__(self, get=None, post=None, put=None):
        self._get = list(get or [])
        self._post = list(post or [])
        self._put = list(put or [])
        self.calls: list[tuple[str, str, dict]] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return self._get.pop(0)

    async def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return self._post.pop(0)

    async def put(self, url, **kwargs):
        self.calls.append(("PUT", url, kwargs))
        return self._put.pop(0)


def _request(**overrides) -> PublicationRequest:
    values = {
        "secret": "secret",
        "title": "Architecture",
        "content": "![x](https://api.example/api/v1/assets/job/one.png)",
        "canonical_url": "https://app.example/share/job",
        "description": "A post",
        "keywords": "AI, Architecture",
    }
    values.update(overrides)
    return PublicationRequest(**values)


@pytest.mark.asyncio
async def test_devto_publisher_posts_and_returns_url() -> None:
    client = FakeHTTPClient(post=[FakeResponse(201, {"url": "https://dev.to/x"})])
    publisher = DevToPublisher(client_factory=lambda: client)

    url = await publisher.publish(_request())

    assert url == "https://dev.to/x"
    method, path, kwargs = client.calls[0]
    assert (method, path) == ("POST", "https://dev.to/api/articles")
    assert kwargs["json"]["article"]["canonical_url"].endswith("/job")
    assert kwargs["json"]["article"]["tags"] == ["ai", "architecture"]


@pytest.mark.asyncio
async def test_devto_publisher_updates_existing_article() -> None:
    client = FakeHTTPClient(
        put=[FakeResponse(200, {"url": "https://dev.to/x"})]
    )
    publisher = DevToPublisher(client_factory=lambda: client)

    await publisher.publish(_request(existing_url="https://dev.to/x-123"))

    assert client.calls[0][1] == "https://dev.to/api/articles/123"


@pytest.mark.asyncio
async def test_hashnode_publisher_sends_graphql_input() -> None:
    client = FakeHTTPClient(
        post=[
            FakeResponse(
                200,
                {"data": {"publishPost": {"post": {"url": "https://hashnode/x"}}}},
            )
        ]
    )
    publisher = HashnodePublisher(client_factory=lambda: client)

    url = await publisher.publish(
        _request(config={"publication_id": "pub-1"})
    )

    assert url == "https://hashnode/x"
    variables = client.calls[0][2]["json"]["variables"]
    assert variables["input"]["publicationId"] == "pub-1"
    assert variables["input"]["coverImageOptions"]["coverImageURL"].endswith(
        "one.png"
    )


@pytest.mark.asyncio
async def test_hashnode_uses_a_cdn_image_as_cover() -> None:
    client = FakeHTTPClient(
        post=[
            FakeResponse(
                200,
                {"data": {"publishPost": {"post": {"url": "https://hashnode/x"}}}},
            )
        ]
    )
    publisher = HashnodePublisher(client_factory=lambda: client)

    await publisher.publish(
        _request(
            config={"publication_id": "pub-1"},
            content="![x](https://cdn.example/images/1/job/one.png)",
        )
    )

    variables = client.calls[0][2]["json"]["variables"]
    assert variables["input"]["coverImageOptions"]["coverImageURL"] == (
        "https://cdn.example/images/1/job/one.png"
    )


@pytest.mark.asyncio
async def test_hashnode_surfaces_http_errors() -> None:
    client = FakeHTTPClient(post=[FakeResponse(500, text="boom")])
    publisher = HashnodePublisher(client_factory=lambda: client)

    with pytest.raises(PublisherError) as caught:
        await publisher.publish(_request(config={"publication_id": "pub-1"}))
    assert caught.value.status_code == 500


@pytest.mark.asyncio
async def test_medium_publisher_fetches_user_then_posts() -> None:
    client = FakeHTTPClient(
        get=[FakeResponse(200, {"data": {"id": "user-1"}})],
        post=[FakeResponse(201, {"data": {"url": "https://medium/x"}})],
    )
    publisher = MediumPublisher(client_factory=lambda: client)

    url = await publisher.publish(_request())

    assert url == "https://medium/x"
    assert client.calls[0][1] == "https://api.medium.com/v1/me"
    assert client.calls[1][1].endswith("/users/user-1/posts")


@pytest.mark.asyncio
async def test_publisher_errors_are_safe() -> None:
    client = FakeHTTPClient(
        post=[FakeResponse(401, text="unauthorized")]
    )
    publisher = DevToPublisher(client_factory=lambda: client)

    with pytest.raises(PublisherError) as exc:
        await publisher.publish(_request())
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_publishers_validate_credentials() -> None:
    publisher = DevToPublisher()
    assert await publisher.validate(_request()) is True
    assert await publisher.validate(_request(secret="")) is False


@pytest.mark.asyncio
async def test_hashnode_requires_publication_configuration() -> None:
    publisher = HashnodePublisher(client_factory=lambda: FakeHTTPClient())
    with pytest.raises(PublisherError):
        await publisher.publish(_request(config={}))


@pytest.mark.asyncio
async def test_linkedin_refresh_returns_new_credentials(monkeypatch) -> None:
    client = FakeHTTPClient(
        post=[
            FakeResponse(
                200,
                {
                    "access_token": "new-access",
                    "refresh_token": "new-refresh",
                    "expires_in": 3600,
                },
            )
        ]
    )
    monkeypatch.setattr(
        "app.adapters.publishers.httpx.AsyncClient",
        lambda *args, **kwargs: client,
    )
    publisher = LinkedInPublisher(
        api=None,  # type: ignore[arg-type]
        settings=SimpleNamespace(
            linkedin_client_id="client",
            linkedin_client_secret="secret",
        ),
    )
    refreshed = await publisher.refresh(
        _request(refresh_token="old-refresh", config={"urn": "urn:li:person:1"})
    )
    assert refreshed is not None
    assert refreshed.secret == "new-access"
    assert refreshed.refresh_token == "new-refresh"
