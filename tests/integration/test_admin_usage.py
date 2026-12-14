from app.domain.usage import bind_usage, record_usage, reset_usage
from app.services import usage_service
from tests.helpers import auth_headers, create_user


def test_admin_can_read_usage_and_evals(client) -> None:
    admin = create_user(is_admin=True)
    user = create_user()
    token = bind_usage("job-admin-usage", user.id or 0, usage_service.record)
    try:
        record_usage(
            provider="openai",
            model="gpt-test",
            operation="writer",
            input_tokens=100,
            output_tokens=50,
            estimated_cost_usd=0.02,
        )
    finally:
        reset_usage(token)

    usage = client.get("/api/v1/admin/usage", headers=auth_headers(admin))
    assert usage.status_code == 200
    assert usage.json()["total_cost_usd"] >= 0.02
    assert any(
        item["model"] == "gpt-test" for item in usage.json()["by_model"]
    )

    evals = client.get("/api/v1/admin/evals", headers=auth_headers(admin))
    assert evals.status_code == 200
    assert isinstance(evals.json(), list)
