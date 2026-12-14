def test_healthz_returns_ok(client) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-ID"]


def test_readyz_checks_the_database(client) -> None:
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readyz_requires_queue_when_durable_jobs_are_enabled(client, monkeypatch) -> None:
    from app import health

    monkeypatch.setattr(health.settings, "use_durable_jobs", True)
    monkeypatch.setattr(health.settings, "redis_url", None)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["detail"] == "job queue not ready"


def test_request_id_is_echoed_when_safe(client) -> None:
    response = client.get("/healthz", headers={"X-Request-ID": "test-request-123"})
    assert response.headers["X-Request-ID"] == "test-request-123"


def test_unsafe_request_id_is_replaced(client) -> None:
    response = client.get("/healthz", headers={"X-Request-ID": "bad\nvalue"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != "bad\nvalue"
    assert len(response.headers["X-Request-ID"]) > 10
