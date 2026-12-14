"""Server-authoritative Razorpay payments.

The browser is never trusted with a plan, amount, or credit count. The server
persists the order it created, verifies the payment against Razorpay, and grants
credits exactly once keyed by the Razorpay payment ID.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional
from uuid import uuid4

from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from ..domain.payments import (
    PaymentConfigurationError as PaymentConfigurationError,
)
from ..domain.payments import (
    PaymentConflict as PaymentConflict,
)
from ..domain.payments import (
    PaymentError as PaymentError,
)
from ..domain.payments import (
    PaymentGatewayError as PaymentGatewayError,
)
from ..domain.payments import (
    PaymentMismatch as PaymentMismatch,
)
from ..domain.payments import (
    PaymentNotCaptured as PaymentNotCaptured,
)
from ..domain.payments import (
    PaymentNotFound as PaymentNotFound,
)
from ..domain.payments import (
    PaymentSignatureError as PaymentSignatureError,
)
from ..domain.payments import (
    UnknownPlan as UnknownPlan,
)
from ..ports.payments import PaymentGateway
from ..repositories.payments import PaymentRepository
from ..repositories.users import UserRepository
from ..schemas.db_models import PaymentEvent, PaymentOrder, Transaction, User
from ..utils.time import utcnow
from .credit_service import credit_service


class Plan(BaseModel):
    id: str
    name: str
    price_paise: int
    credits: int
    currency: str = "INR"


PLANS: dict[str, Plan] = {
    "basic": Plan(id="basic", name="Creator Pack", price_paise=99900, credits=20),
    "pro": Plan(id="pro", name="Power User", price_paise=199900, credits=50),
}


@dataclass
class GrantResult:
    transaction: Transaction
    already_processed: bool


def get_plan(plan_id: str) -> Plan:
    plan = PLANS.get(plan_id)
    if not plan:
        raise UnknownPlan(f"Unknown plan: {plan_id}")
    return plan


def public_plans() -> list[Plan]:
    return list(PLANS.values())


gateway: PaymentGateway | None = None


def _gateway() -> PaymentGateway:
    if gateway is None:
        raise PaymentConfigurationError("Razorpay is not configured.")
    return gateway


def _utcnow() -> datetime:
    return utcnow()


def _amount(entity: dict[str, Any]) -> int:
    try:
        return int(entity.get("amount"))
    except (TypeError, ValueError) as exc:
        raise PaymentMismatch("Payment amount is missing or invalid.") from exc


def _validate_order_entity(order: PaymentOrder, entity: dict[str, Any]) -> None:
    if entity.get("id") != order.provider_order_id:
        raise PaymentMismatch("Payment order does not match.")
    if _amount(entity) != order.amount:
        raise PaymentMismatch("Payment amount does not match the order.")
    if entity.get("currency") != order.currency:
        raise PaymentMismatch("Payment currency does not match the order.")
    if entity.get("status") in {"failed", "cancelled"}:
        raise PaymentConflict("Payment order is not payable.")

    notes = entity.get("notes") or {}
    if notes:
        if str(notes.get("user_id")) != str(order.user_id):
            raise PaymentMismatch("Payment order belongs to another user.")
        if notes.get("plan") != order.plan:
            raise PaymentMismatch("Payment order plan does not match.")


def _validate_payment_entity(order: PaymentOrder, entity: dict[str, Any]) -> None:
    if entity.get("order_id") != order.provider_order_id:
        raise PaymentMismatch("Payment belongs to another order.")
    if _amount(entity) != order.amount:
        raise PaymentMismatch("Captured amount does not match the order.")
    if entity.get("currency") != order.currency:
        raise PaymentMismatch("Captured currency does not match the order.")
    if entity.get("status") != "captured":
        raise PaymentNotCaptured("Payment is not captured yet.")


def create_payment_order(
    session: Session,
    user: User,
    plan_id: str,
) -> PaymentOrder:
    plan = get_plan(plan_id)
    receipt = f"authograph_{user.id}_{uuid4().hex[:12]}"

    entity = _gateway().create_order(
        amount=plan.price_paise,
        currency=plan.currency,
        receipt=receipt,
        notes={"user_id": str(user.id), "plan": plan.id},
    )

    if not entity.get("id"):
        raise PaymentGatewayError("Razorpay did not return an order ID.")

    order = PaymentOrder(
        user_id=user.id or 0,
        plan=plan.id,
        amount=plan.price_paise,
        currency=plan.currency,
        credits=plan.credits,
        provider_order_id=entity["id"],
        status="created",
        receipt=receipt,
        expires_at=_utcnow() + timedelta(minutes=30),
    )
    session.add(order)
    try:
        session.commit()
        session.refresh(order)
    except IntegrityError as exc:
        session.rollback()
        raise PaymentConflict("Could not create a unique payment order.") from exc

    return order


def grant_credits_once(
    session: Session,
    order: PaymentOrder,
    payment_id: str,
) -> GrantResult:
    """Grant the order's credits exactly once, keyed by payment ID."""
    existing = PaymentRepository(session).get_transaction_by_payment_id(
        payment_id
    )
    if existing:
        if existing.razorpay_order_id != order.provider_order_id:
            raise PaymentConflict("This payment is already used for another order.")
        if order.status != "paid" or order.provider_payment_id != payment_id:
            order.status = "paid"
            order.provider_payment_id = payment_id
            order.updated_at = _utcnow()
            session.add(order)
            session.commit()
        return GrantResult(transaction=existing, already_processed=True)

    user = UserRepository(session).get(order.user_id)
    if not user:
        raise PaymentNotFound("The user for this order no longer exists.")

    transaction = Transaction(
        user_id=order.user_id,
        plan=order.plan,
        amount=order.amount,
        credits_added=order.credits,
        razorpay_order_id=order.provider_order_id,
        razorpay_payment_id=payment_id,
    )
    credit_service.grant(
        session,
        order.user_id,
        order.credits,
        reason="payment",
        ref_type="payment_order",
        ref_id=order.provider_order_id,
        idempotency_key=f"payment:{payment_id}",
        commit=False,
    )
    order.status = "paid"
    order.provider_payment_id = payment_id
    order.updated_at = _utcnow()

    session.add(transaction)
    session.add(order)

    try:
        session.commit()
        session.refresh(transaction)
    except IntegrityError as exc:
        session.rollback()
        existing = PaymentRepository(session).get_transaction_by_payment_id(
            payment_id
        )
        if existing:
            return GrantResult(transaction=existing, already_processed=True)
        raise PaymentConflict("This payment was already processed.") from exc

    return GrantResult(transaction=transaction, already_processed=False)


def verify_checkout_payment(
    session: Session,
    user: User,
    order_id: str,
    payment_id: str,
    signature: str,
) -> GrantResult:
    order = PaymentRepository(session).get_order_by_provider_id(order_id)
    if not order or order.user_id != user.id:
        raise PaymentNotFound("Payment order not found.")

    if order.status == "paid":
        existing = PaymentRepository(session).get_transaction_by_payment_id(
            payment_id
        )
        if existing:
            return GrantResult(transaction=existing, already_processed=True)
        raise PaymentConflict("This order has already been paid.")

    if order.status in {"failed", "expired"}:
        raise PaymentConflict("This payment order is no longer payable.")
    if order.expires_at and order.expires_at < _utcnow():
        order.status = "expired"
        order.updated_at = _utcnow()
        session.add(order)
        session.commit()
        raise PaymentConflict("This payment order has expired.")

    _gateway().verify_payment_signature(
        {
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature,
        }
    )

    order_entity = _gateway().fetch_order(order_id)
    payment_entity = _gateway().fetch_payment(payment_id)
    _validate_order_entity(order, order_entity)
    _validate_payment_entity(order, payment_entity)

    return grant_credits_once(session, order, payment_id)


def _event_id(raw_body: str, header_event_id: Optional[str]) -> str:
    return header_event_id or hashlib.sha256(raw_body.encode("utf-8")).hexdigest()


def _payment_entity(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return payload["payload"]["payment"]["entity"]
    except (KeyError, TypeError) as exc:
        raise PaymentMismatch("Webhook payload is missing the payment entity.") from exc


def _refund_entity(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return payload["payload"]["refund"]["entity"]
    except (KeyError, TypeError) as exc:
        raise PaymentMismatch("Webhook payload is missing the refund entity.") from exc


def handle_webhook(
    session: Session,
    raw_body: str,
    signature: str,
    header_event_id: Optional[str],
) -> tuple[PaymentEvent, bool]:
    _gateway().verify_webhook_signature(raw_body, signature)

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise PaymentMismatch("Webhook payload is not valid JSON.") from exc
    if not isinstance(payload, dict):
        raise PaymentMismatch("Webhook payload must be an object.")

    event_type = payload.get("event") or "unknown"
    event_id = _event_id(raw_body, header_event_id)

    existing = PaymentRepository(session).get_event(event_id)
    if existing:
        return existing, True

    event = PaymentEvent(
        provider_event_id=event_id,
        event_type=event_type,
        payload_json=raw_body,
        status="processed",
        processed_at=_utcnow(),
    )
    session.add(event)

    try:
        if event_type == "payment.captured":
            entity = _payment_entity(payload)
            order = PaymentRepository(session).get_order_by_provider_id(
                str(entity.get("order_id"))
            )
            if not order:
                event.status = "ignored"
            else:
                order_entity = payload.get("payload", {}).get("order", {}).get("entity")
                if order_entity:
                    _validate_order_entity(order, order_entity)
                _validate_payment_entity(order, entity)
                grant_credits_once(session, order, entity["id"])
        elif event_type == "payment.failed":
            entity = _payment_entity(payload)
            order = PaymentRepository(session).get_order_by_provider_id(
                str(entity.get("order_id"))
            )
            if order and order.status != "paid":
                order.status = "failed"
                order.updated_at = _utcnow()
                session.add(order)
        elif event_type == "refund.processed":
            entity = _refund_entity(payload)
            refund_id = entity.get("id") or event_id
            payment_id = entity.get("payment_id")
            try:
                refund_amount = int(entity.get("amount") or 0)
            except (TypeError, ValueError) as exc:
                raise PaymentMismatch("Refund amount is invalid.") from exc
            transaction = PaymentRepository(
                session
            ).get_transaction_by_payment_id(payment_id or "")
            order = PaymentRepository(session).get_order_by_payment_id(
                payment_id or ""
            )
            if transaction and order and refund_amount == order.amount:
                credit_service.refund(
                    session,
                    order.user_id,
                    order.credits,
                    reason="payment_refund",
                    ref_type="payment_refund",
                    ref_id=str(refund_id),
                    idempotency_key=f"refund:{refund_id}",
                    commit=False,
                )
                order.status = "refunded"
                order.updated_at = _utcnow()
                session.add(order)
            else:
                event.status = "ignored"
        else:
            event.status = "ignored"

        session.add(event)
        session.commit()
        session.refresh(event)
    except IntegrityError as exc:
        session.rollback()
        existing = PaymentRepository(session).get_event(event_id)
        if existing:
            return existing, True
        raise PaymentConflict("Webhook event was already processed.") from exc
    except Exception:
        session.rollback()
        raise

    return event, False


def reconcile_payments(session: Session) -> list[dict[str, Any]]:
    """Return mismatches between paid orders, transactions, and amounts."""
    mismatches: list[dict[str, Any]] = []

    repo = PaymentRepository(session)
    for order in repo.list_paid_orders():
        txn = repo.get_transaction_by_order_id(order.provider_order_id)
        if not txn:
            mismatches.append(
                {
                    "type": "paid_order_without_transaction",
                    "order_id": order.provider_order_id,
                }
            )
            continue
        if txn.amount != order.amount or txn.credits_added != order.credits:
            mismatches.append(
                {
                    "type": "amount_or_credits_mismatch",
                    "order_id": order.provider_order_id,
                }
            )
        if txn.user_id != order.user_id:
            mismatches.append(
                {
                    "type": "user_mismatch",
                    "order_id": order.provider_order_id,
                }
            )
        if (
            order.provider_payment_id
            and txn.razorpay_payment_id != order.provider_payment_id
        ):
            mismatches.append(
                {
                    "type": "payment_id_mismatch",
                    "order_id": order.provider_order_id,
                }
            )

    for txn in repo.list_transactions():
        order = repo.get_order_by_provider_id(txn.razorpay_order_id)
        if not order:
            mismatches.append(
                {
                    "type": "transaction_without_order",
                    "payment_id": txn.razorpay_payment_id,
                }
            )

    return mismatches
