def test_healthz_returns_ok(client) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["version"]
    assert response.headers["X-Request-ID"]


def test_readyz_checks_the_database_and_storage(client) -> None:
    response = client.get("/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["storage"] == "ok"


def test_readyz_requires_queue_when_durable_jobs_are_enabled(client, monkeypatch) -> None:
    from app import health

    monkeypatch.setattr(health.settings, "use_durable_jobs", True)
    monkeypatch.setattr(health.settings, "redis_url", None)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert response.json()["checks"]["queue"] == "error"


def test_readyz_fails_when_storage_is_unavailable(client, monkeypatch) -> None:
    from app import health

    monkeypatch.setattr(health.storage_service, "ready", lambda: False)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["checks"]["storage"] == "error"


def test_request_id_is_echoed_when_safe(client) -> None:
    response = client.get("/healthz", headers={"X-Request-ID": "test-request-123"})
    assert response.headers["X-Request-ID"] == "test-request-123"


def test_unsafe_request_id_is_replaced(client) -> None:
    response = client.get("/healthz", headers={"X-Request-ID": "bad\nvalue"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != "bad\nvalue"
    assert len(response.headers["X-Request-ID"]) > 10
