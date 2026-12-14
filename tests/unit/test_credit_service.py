from uuid import uuid4

import pytest
from sqlmodel import select

from app.database import get_session
from app.schemas.db_models import Blog, CreditHold, CreditLedger, User
from app.services.credit_service import (
    CreditConflict,
    InsufficientCredits,
    credit_service,
    reconcile_credits,
)
from tests.helpers import create_user


def _ledger(user_id: int) -> list[CreditLedger]:
    with next(get_session()) as session:
        return list(
            session.exec(
                select(CreditLedger)
                .where(CreditLedger.user_id == user_id)
                .order_by(CreditLedger.id)
            ).all()
        )


def _hold(job_id: str) -> CreditHold | None:
    with next(get_session()) as session:
        return session.exec(
            select(CreditHold).where(CreditHold.job_id == job_id)
        ).first()


def _cached(user_id: int) -> int:
    with next(get_session()) as session:
        return session.get(User, user_id).credits_left


def test_opening_balance_is_created_once() -> None:
    user = create_user(credits_left=4)

    with next(get_session()) as session:
        assert credit_service.balance(session, user.id or 0) == 4
    with next(get_session()) as session:
        assert credit_service.balance(session, user.id or 0) == 4

    entries = _ledger(user.id or 0)
    assert len(entries) == 1
    assert entries[0].reason == "opening_balance"
    assert entries[0].delta == 4
    assert _cached(user.id or 0) == 4


def test_hold_capture_and_release_are_idempotent() -> None:
    user = create_user(credits_left=3)
    user_id = user.id or 0
    job_id = f"job-{uuid4().hex}"

    with next(get_session()) as session:
        credit_service.hold(session, user_id, job_id)
    assert _cached(user_id) == 2
    assert _hold(job_id).status == "held"

    with next(get_session()) as session:
        hold = credit_service.hold(session, user_id, job_id)
        assert hold.status == "held"
    assert _cached(user_id) == 2

    with next(get_session()) as session:
        credit_service.capture(session, user_id, job_id)
    assert _cached(user_id) == 2
    assert _hold(job_id).status == "captured"

    with next(get_session()) as session:
        credit_service.release(session, user_id, job_id)
    assert _cached(user_id) == 2

    second_job = f"job-{uuid4().hex}"
    with next(get_session()) as session:
        credit_service.hold(session, user_id, second_job)
    assert _cached(user_id) == 1
    with next(get_session()) as session:
        credit_service.release(session, user_id, second_job)
    with next(get_session()) as session:
        credit_service.release(session, user_id, second_job)

    assert _cached(user_id) == 2
    assert _hold(second_job).status == "released"
    reasons = [entry.reason for entry in _ledger(user_id)]
    assert reasons.count("hold") == 2
    assert reasons.count("release") == 1
    assert reasons.count("capture") == 1


def test_insufficient_credits_do_not_create_a_hold() -> None:
    user = create_user(credits_left=1)
    user_id = user.id or 0
    first = f"job-{uuid4().hex}"
    second = f"job-{uuid4().hex}"

    with next(get_session()) as session:
        credit_service.hold(session, user_id, first)

    with next(get_session()) as session:
        with pytest.raises(InsufficientCredits):
            credit_service.hold(session, user_id, second)

    assert _cached(user_id) == 0
    assert _hold(second) is None


def test_grant_and_adjust_are_idempotent() -> None:
    user = create_user(credits_left=3)
    user_id = user.id or 0

    with next(get_session()) as session:
        first = credit_service.grant(
            session,
            user_id,
            20,
            reason="payment",
            ref_type="payment_order",
            ref_id="order-1",
            idempotency_key="payment:pay-1",
        )
        second = credit_service.grant(
            session,
            user_id,
            20,
            reason="payment",
            ref_type="payment_order",
            ref_id="order-1",
            idempotency_key="payment:pay-1",
        )
    assert first.already_processed is False
    assert second.already_processed is True
    assert _cached(user_id) == 23

    with next(get_session()) as session:
        credit_service.adjust(
            session,
            user_id,
            9,
            actor_id=1,
            idempotency_key="adjust:test",
        )
    assert _cached(user_id) == 9
    assert sum(entry.delta for entry in _ledger(user_id)) == 9


def test_reconcile_balances_holds_and_mismatches() -> None:
    user = create_user(credits_left=3)
    user_id = user.id or 0
    job_id = f"job-{uuid4().hex}"

    with next(get_session()) as session:
        credit_service.balance(session, user_id)
    with next(get_session()) as session:
        credit_service.hold(session, user_id, job_id)
    with next(get_session()) as session:
        assert reconcile_credits(session) == []

    with next(get_session()) as session:
        stored = session.get(User, user_id)
        stored.credits_left = 99
        session.add(stored)
        session.commit()

    with next(get_session()) as session:
        mismatches = reconcile_credits(session)
    assert any(item["type"] == "user_balance_mismatch" for item in mismatches)


def test_reconcile_detects_hold_status_mismatch_for_blog() -> None:
    user = create_user(credits_left=3)
    job_id = f"job-{uuid4().hex}"
    with next(get_session()) as session:
        credit_service.hold(session, user.id or 0, job_id)
        session.add(
            Blog(
                job_id=job_id,
                user_id=user.id,
                topic="Completed without capture",
                status="completed",
            )
        )
        session.commit()

    with next(get_session()) as session:
        mismatches = reconcile_credits(session)

    assert any(
        item["type"] == "blog_hold_mismatch" and item["job_id"] == job_id
        for item in mismatches
    )


def test_released_hold_cannot_be_reused() -> None:
    user = create_user(credits_left=3)
    job_id = f"job-{uuid4().hex}"

    with next(get_session()) as session:
        credit_service.hold(session, user.id or 0, job_id)
        credit_service.release(session, user.id or 0, job_id)

    with next(get_session()) as session:
        with pytest.raises(CreditConflict):
            credit_service.hold(session, user.id or 0, job_id)
