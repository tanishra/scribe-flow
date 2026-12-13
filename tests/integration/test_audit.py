from types import SimpleNamespace

from sqlmodel import select

from app.database import get_session
from app.routers import payment as payment_router
from app.schemas.db_models import AuditLog
from tests.helpers import auth_headers, create_user


def _last(action: str) -> AuditLog | None:
    with next(get_session()) as session:
        return session.exec(
            select(AuditLog)
            .where(AuditLog.action == action)
            .order_by(AuditLog.id.desc())
        ).first()


def test_admin_credit_change_writes_an_audit_row(client) -> None:
    admin = create_user(is_admin=True)
    user = create_user(credits_left=3)

    response = client.post(
        f"/api/v1/admin/users/{user.id}/credits?credits=9",
        headers=auth_headers(admin),
    )
    assert response.status_code == 200

    entry = _last("admin.credits_changed")
    assert entry is not None
    assert entry.actor_id == admin.id
    assert entry.target_id == str(user.id)
    assert '"before": 3' in entry.metadata_json
    assert '"after": 9' in entry.metadata_json


def test_user_deactivation_writes_an_audit_row(client) -> None:
    admin = create_user(is_admin=True)
    user = create_user()

    response = client.delete(
        f"/api/v1/admin/users/{user.id}",
        headers=auth_headers(admin),
    )
    assert response.status_code == 200

    entry = _last("admin.user_deactivated")
    assert entry is not None
    assert entry.actor_id == admin.id
    assert entry.target_id == str(user.id)


def test_payment_credit_grant_writes_an_audit_row(client, monkeypatch) -> None:
    user = create_user()
    result = SimpleNamespace(
        transaction=SimpleNamespace(credits_added=20),
        already_processed=False,
    )
    monkeypatch.setattr(
        payment_router.payment_service,
        "verify_checkout_payment",
        lambda *args, **kwargs: result,
    )

    response = client.post(
        "/api/v1/payment/verify",
        headers=auth_headers(user),
        json={
            "razorpay_order_id": "order_test",
            "razorpay_payment_id": "pay_test",
            "razorpay_signature": "signature",
        },
    )

    assert response.status_code == 200
    entry = _last("payment.credits_granted")
    assert entry is not None
    assert entry.actor_id == user.id
    assert entry.target_id == "order_test"
    assert '"credits": 20' in entry.metadata_json


def test_non_admin_cannot_read_the_audit_log(client) -> None:
    user = create_user()

    response = client.get(
        "/api/v1/admin/audit",
        headers=auth_headers(user),
    )

    assert response.status_code == 403


def test_admin_can_read_the_audit_log(client) -> None:
    admin = create_user(is_admin=True)
    user = create_user()
    client.post(
        f"/api/v1/admin/users/{user.id}/credits?credits=5",
        headers=auth_headers(admin),
    )

    response = client.get(
        "/api/v1/admin/audit?limit=50",
        headers=auth_headers(admin),
    )

    assert response.status_code == 200
    actions = [entry["action"] for entry in response.json()]
    assert "admin.credits_changed" in actions
