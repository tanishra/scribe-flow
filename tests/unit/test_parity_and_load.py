from scripts.check_parity import compare_env, compare_ready
from scripts.load.check_p95 import main as p95_main


def test_parity_flags_missing_and_mismatched_keys() -> None:
    left = {
        "ENVIRONMENT": "staging",
        "DATABASE_URL": "postgresql://x",
        "REDIS_URL": "redis://x",
        "SECRET_KEY": "x",
        "ENCRYPTION_KEY": "x",
        "PUBLIC_APP_URL": "https://staging",
        "PUBLIC_API_URL": "https://api.staging",
        "USE_DURABLE_JOBS": "true",
        "USE_OBJECT_STORAGE": "true",
        "LOG_JSON": "true",
        "METRICS_ENABLED": "true",
    }
    right = dict(left)
    right["USE_DURABLE_JOBS"] = "false"
    right.pop("METRICS_ENABLED")

    problems = compare_env(left, right)

    assert any("USE_DURABLE_JOBS differs" in item for item in problems)
    assert any("right: missing METRICS_ENABLED" in item for item in problems)


def test_parity_compares_ready_checks() -> None:
    left = {
        "status": "ready",
        "checks": {"database": "ok", "storage": "ok", "migration": "0014"},
    }
    right = {
        "status": "ready",
        "checks": {"database": "ok", "storage": "error", "migration": "0014"},
    }

    problems = compare_ready(left, right)

    assert "storage differs: ok != error" in problems


def test_load_p95_gate(monkeypatch) -> None:
    monkeypatch.setattr(
        "sys.argv",
        ["check_p95.py", "250"],
    )
    assert p95_main() == 0
    monkeypatch.setattr(
        "sys.argv",
        ["check_p95.py", "350"],
    )
    assert p95_main() == 1
