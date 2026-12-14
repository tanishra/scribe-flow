from datetime import timedelta
from uuid import uuid4

import pytest
from sqlmodel import select

from app.database import get_session
from app.schemas.db_models import PaymentOrder, Transaction, User
from app.services import payment_service
from app.services.credit_service import credit_service
from app.services.payment_service import (
    PaymentConflict,
    PaymentMismatch,
    PaymentNotCaptured,
    PaymentNotFound,
    PaymentSignatureError,
)
from app.utils.time import utcnow
from tests.fakes import FakeGateway


def _user() -> User:
    with next(get_session()) as session:
        user = User(email=f"pay-{uuid4().hex}@example.com", credits_left=3)
        session.add(user)
        session.commit()
        session.refresh(user)
        credit_service.ensure_account(session, user.id or 0, commit=True)
        return user


def _order(fake: FakeGateway, plan: str = "basic"):
    user = _user()
    with next(get_session()) as session:
        order = payment_service.create_payment_order(session, user, plan)
        return user, order


def _captured_order(fake: FakeGateway, plan: str = "basic", payment_id=None):
    user, order = _order(fake, plan)
    payment_id = fake.mark_captured(order.provider_order_id, payment_id)
    return user, order, payment_id


def test_plan_catalog_is_server_owned():
    assert payment_service.get_plan("basic").price_paise == 99900
    assert payment_service.get_plan("basic").credits == 20
    assert payment_service.get_plan("pro").price_paise == 199900
    assert payment_service.get_plan("pro").credits == 50
    with pytest.raises(payment_service.UnknownPlan):
        payment_service.get_plan("free")


def test_create_order_uses_server_plan(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user = _user()

    with next(get_session()) as session:
        order = payment_service.create_payment_order(session, user, "basic")

    assert order.amount == 99900
    assert order.credits == 20
    assert order.provider_order_id == fake.created[0]["id"]
    assert fake.created[0]["notes"] == {"user_id": str(user.id), "plan": "basic"}


def test_verify_grants_exactly_once(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user, order, payment_id = _captured_order(fake)

    with next(get_session()) as session:
        fresh_user = session.get(User, user.id)
        first = payment_service.verify_checkout_payment(
            session, fresh_user, order.provider_order_id, payment_id, "sig"
        )
        second = payment_service.verify_checkout_payment(
            session, fresh_user, order.provider_order_id, payment_id, "sig"
        )

    assert first.already_processed is False
    assert second.already_processed is True

    with next(get_session()) as session:
        fresh_user = session.get(User, user.id)
        assert fresh_user.credits_left == 23
        assert len(
            session.exec(
                select(Transaction).where(Transaction.user_id == user.id)
            ).all()
        ) == 1


def test_verify_rejects_amount_mismatch(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user, order, _ = _captured_order(fake)
    bad_payment_id = fake.mark_captured(order.provider_order_id, amount=1)

    with next(get_session()) as session:
        with pytest.raises(PaymentMismatch):
            payment_service.verify_checkout_payment(
                session,
                session.get(User, user.id),
                order.provider_order_id,
                bad_payment_id,
                "sig",
            )


def test_verify_rejects_currency_mismatch(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user, order, _ = _captured_order(fake)
    bad_payment_id = fake.mark_captured(order.provider_order_id, currency="USD")

    with next(get_session()) as session:
        with pytest.raises(PaymentMismatch):
            payment_service.verify_checkout_payment(
                session,
                session.get(User, user.id),
                order.provider_order_id,
                bad_payment_id,
                "sig",
            )


def test_verify_rejects_uncaptured_payment(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user, order = _order(fake)
    payment_id = fake.mark_captured(
        order.provider_order_id, status="authorized"
    )

    with next(get_session()) as session:
        with pytest.raises(PaymentNotCaptured):
            payment_service.verify_checkout_payment(
                session,
                session.get(User, user.id),
                order.provider_order_id,
                payment_id,
                "sig",
            )


def test_verify_rejects_other_user(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    _, order, payment_id = _captured_order(fake)
    other = _user()

    with next(get_session()) as session:
        with pytest.raises(PaymentNotFound):
            payment_service.verify_checkout_payment(
                session, other, order.provider_order_id, payment_id, "sig"
            )


def test_verify_rejects_bad_signature(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user, order, payment_id = _captured_order(fake)
    fake.signature_valid = False

    with next(get_session()) as session:
        with pytest.raises(PaymentSignatureError):
            payment_service.verify_checkout_payment(
                session,
                session.get(User, user.id),
                order.provider_order_id,
                payment_id,
                "bad",
            )


def test_verify_rejects_expired_order(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user, order, payment_id = _captured_order(fake)

    with next(get_session()) as session:
        db_order = session.get(PaymentOrder, order.id)
        db_order.expires_at = utcnow() - timedelta(minutes=1)
        session.add(db_order)
        session.commit()

        with pytest.raises(PaymentConflict):
            payment_service.verify_checkout_payment(
                session,
                session.get(User, user.id),
                order.provider_order_id,
                payment_id,
                "sig",
            )


def test_webhook_captured_grants_once(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user, order, payment_id = _captured_order(fake)

    body = f'{{"event":"payment.captured","payload":{{"payment":{{"entity":{{"id":"{payment_id}","order_id":"{order.provider_order_id}","amount":99900,"currency":"INR","status":"captured"}}}}}}}}'

    with next(get_session()) as session:
        first, already = payment_service.handle_webhook(session, body, "sig", "evt_1")
        second, already_second = payment_service.handle_webhook(session, body, "sig", "evt_1")

    assert first.event_type == "payment.captured"
    assert already is False
    assert already_second is True
    assert second.provider_event_id == "evt_1"

    with next(get_session()) as session:
        assert session.get(User, user.id).credits_left == 23
        assert len(
            session.exec(
                select(Transaction).where(Transaction.user_id == user.id)
            ).all()
        ) == 1


def test_webhook_failed_does_not_grant(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user, order = _order(fake)
    body = f'{{"event":"payment.failed","payload":{{"payment":{{"entity":{{"id":"pay_1","order_id":"{order.provider_order_id}","amount":99900,"currency":"INR","status":"failed"}}}}}}}}'

    with next(get_session()) as session:
        payment_service.handle_webhook(session, body, "sig", "evt_failed")

    with next(get_session()) as session:
        assert session.get(User, user.id).credits_left == 3
        db_order = session.exec(
            select(PaymentOrder).where(PaymentOrder.provider_order_id == order.provider_order_id)
        ).first()
        assert db_order.status == "failed"


def test_webhook_bad_signature_is_rejected(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    fake.webhook_valid = False

    with next(get_session()) as session:
        with pytest.raises(PaymentSignatureError):
            payment_service.handle_webhook(session, "{}", "bad", "evt_bad")


def test_reconcile_successful_payment_has_no_mismatch(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user, order, payment_id = _captured_order(fake)

    with next(get_session()) as session:
        payment_service.verify_checkout_payment(
            session,
            session.get(User, user.id),
            order.provider_order_id,
            payment_id,
            "sig",
        )
        mismatches = payment_service.reconcile_payments(session)

    assert not any(
        mismatch.get("order_id") == order.provider_order_id
        for mismatch in mismatches
    )


def test_reconcile_detects_missing_transaction(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user = _user()

    with next(get_session()) as session:
        order = PaymentOrder(
            user_id=user.id or 0,
            plan="basic",
            amount=99900,
            currency="INR",
            credits=20,
            provider_order_id="order_orphan",
            status="paid",
        )
        session.add(order)
        session.commit()
        mismatches = payment_service.reconcile_payments(session)

    assert any(m["type"] == "paid_order_without_transaction" for m in mismatches)
