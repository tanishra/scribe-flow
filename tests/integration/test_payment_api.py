import json
from uuid import uuid4

import pytest
from sqlmodel import select

from app.database import get_session
from app.schemas.db_models import PaymentOrder, User
from app.services import payment_service
from tests.fakes import FakeGateway
from tests.helpers import auth_headers, create_user


@pytest.fixture()
def fake_gateway(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    return fake


def _create_order(client, user, plan: str = "basic"):
    response = client.post(
        "/api/v1/payment/create-order",
        headers=auth_headers(user),
        json={"plan": plan},
    )
    assert response.status_code == 200
    return response.json()


def test_plans_are_public(client):
    response = client.get("/api/v1/payment/plans")
    assert response.status_code == 200
    plans = {plan["id"]: plan for plan in response.json()}
    assert plans["basic"]["price_paise"] == 99900
    assert plans["basic"]["credits"] == 20
    assert plans["pro"]["price_paise"] == 199900
    assert plans["pro"]["credits"] == 50


def test_create_order_uses_server_plan(client, fake_gateway):
    user = create_user()

    body = _create_order(client, user, "basic")

    assert body["amount"] == 99900
    assert body["credits"] == 20
    assert body["plan"] == "basic"
    assert fake_gateway.created[0]["amount"] == 99900

    with next(get_session()) as session:
        order = session.exec(
            select(PaymentOrder).where(
                PaymentOrder.provider_order_id == body["order_id"]
            )
        ).first()
        assert order is not None
        assert order.user_id == user.id
        assert order.status == "created"


def test_unknown_plan_is_rejected(client, fake_gateway):
    user = create_user()
    response = client.post(
        "/api/v1/payment/create-order",
        headers=auth_headers(user),
        json={"plan": "free"},
    )
    assert response.status_code == 400


def test_verify_grants_once_and_ignores_client_plan(client, fake_gateway):
    user = create_user()
    order = _create_order(client, user, "basic")
    payment_id = fake_gateway.mark_captured(order["order_id"])

    payload = {
        "razorpay_order_id": order["order_id"],
        "razorpay_payment_id": payment_id,
        "razorpay_signature": "sig",
        "plan": "pro",  # ignored by the server
    }

    first = client.post(
        "/api/v1/payment/verify",
        headers=auth_headers(user),
        json=payload,
    )
    second = client.post(
        "/api/v1/payment/verify",
        headers=auth_headers(user),
        json=payload,
    )

    assert first.status_code == 200
    assert first.json()["credits_added"] == 20
    assert first.json()["already_processed"] is False
    assert second.status_code == 200
    assert second.json()["already_processed"] is True

    with next(get_session()) as session:
        assert session.get(User, user.id).credits_left == 23


def test_verify_rejects_amount_mismatch(client, fake_gateway):
    user = create_user()
    order = _create_order(client, user, "basic")
    payment_id = fake_gateway.mark_captured(order["order_id"], amount=1)

    response = client.post(
        "/api/v1/payment/verify",
        headers=auth_headers(user),
        json={
            "razorpay_order_id": order["order_id"],
            "razorpay_payment_id": payment_id,
            "razorpay_signature": "sig",
        },
    )

    assert response.status_code == 400
    with next(get_session()) as session:
        assert session.get(User, user.id).credits_left == 3


def test_webhook_grants_once_without_browser_verify(client, fake_gateway):
    user = create_user()
    order = _create_order(client, user, "basic")
    payment_id = fake_gateway.mark_captured(order["order_id"])

    event_id = f"evt_{uuid4().hex}"
    payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": payment_id,
                    "order_id": order["order_id"],
                    "amount": 99900,
                    "currency": "INR",
                    "status": "captured",
                }
            }
        },
    }
    headers = {
        "Content-Type": "application/json",
        "X-Razorpay-Signature": "sig",
        "X-Razorpay-Event-Id": event_id,
    }

    first = client.post(
        "/api/v1/payment/webhook",
        content=json.dumps(payload),
        headers=headers,
    )
    second = client.post(
        "/api/v1/payment/webhook",
        content=json.dumps(payload),
        headers=headers,
    )

    assert first.status_code == 200
    assert first.json()["already_processed"] is False
    assert second.status_code == 200
    assert second.json()["already_processed"] is True

    with next(get_session()) as session:
        assert session.get(User, user.id).credits_left == 23


def test_webhook_requires_signature(client, fake_gateway):
    response = client.post(
        "/api/v1/payment/webhook",
        content="{}",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400


def test_webhook_rejects_bad_signature(client, fake_gateway):
    fake_gateway.webhook_valid = False
    response = client.post(
        "/api/v1/payment/webhook",
        content="{}",
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": "bad",
            "X-Razorpay-Event-Id": "evt_bad",
        },
    )
    assert response.status_code == 400


def test_order_ownership_is_enforced(client, fake_gateway):
    owner = create_user()
    other = create_user()
    order = _create_order(client, owner, "basic")

    get_response = client.get(
        f"/api/v1/payment/orders/{order['order_id']}",
        headers=auth_headers(other),
    )
    assert get_response.status_code == 404

    verify_response = client.post(
        "/api/v1/payment/verify",
        headers=auth_headers(other),
        json={
            "razorpay_order_id": order["order_id"],
            "razorpay_payment_id": "pay_other",
            "razorpay_signature": "sig",
        },
    )
    assert verify_response.status_code == 404


def test_get_order_returns_safe_status(client, fake_gateway):
    user = create_user()
    order = _create_order(client, user, "pro")

    response = client.get(
        f"/api/v1/payment/orders/{order['order_id']}",
        headers=auth_headers(user),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "created"
    assert body["credits"] == 50
    assert "razorpay" not in str(body).lower()
