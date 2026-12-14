
import json

from sqlmodel import select

from app.database import get_session
from app.schemas.db_models import AuditLog, CreditHold, CreditLedger, Job, User
from app.services import job_service, payment_service
from app.services.credit_service import reconcile_credits
from app.services.generation_service import GenerationOutput
from tests.fakes import FakeGateway
from tests.helpers import auth_headers, create_user
from workers import generation_worker, reaper


def _hold(job_id: str) -> CreditHold | None:
    with next(get_session()) as session:
        return session.exec(
            select(CreditHold).where(CreditHold.job_id == job_id)
        ).first()


def _entries(user_id: int, reason: str | None = None) -> list[CreditLedger]:
    with next(get_session()) as session:
        statement = select(CreditLedger).where(CreditLedger.user_id == user_id)
        if reason:
            statement = statement.where(CreditLedger.reason == reason)
        return list(session.exec(statement).all())


def _credits(user_id: int) -> int:
    with next(get_session()) as session:
        return session.get(User, user_id).credits_left


async def test_successful_job_holds_then_captures(monkeypatch) -> None:
    user = create_user(credits_left=3)
    with next(get_session()) as session:
        job, _ = job_service.create_job(
            session,
            user=user,
            topic="Ledger job",
            tone="Professional",
        )
        job_id = job.job_id

    assert _credits(user.id or 0) == 2
    assert _hold(job_id).status == "held"
    assert len(_entries(user.id or 0, "hold")) == 1

    async def fake_execute(*args, **kwargs):
        return GenerationOutput(
            plan={"blog_title": "Ledger job"},
            final="# Ledger job\n\nBody.",
        )

    monkeypatch.setattr(
        generation_worker.generation_service,
        "execute_generation",
        fake_execute,
    )
    await generation_worker.generate_blog_job({}, job_id)

    assert _hold(job_id).status == "captured"
    assert _credits(user.id or 0) == 2
    assert len(_entries(user.id or 0, "capture")) == 1

    with next(get_session()) as session:
        assert reconcile_credits(session) == []


async def test_failed_job_releases_the_hold(monkeypatch) -> None:
    user = create_user(credits_left=3)
    with next(get_session()) as session:
        job, _ = job_service.create_job(
            session,
            user=user,
            topic="Failure",
            tone="Professional",
        )
        job_id = job.job_id
        stored = session.get(Job, job_id)
        stored.max_attempts = 1
        session.add(stored)
        session.commit()

    async def boom(*args, **kwargs):
        raise RuntimeError("provider failed")

    monkeypatch.setattr(
        generation_worker.generation_service,
        "execute_generation",
        boom,
    )
    await generation_worker.generate_blog_job({}, job_id)

    assert _hold(job_id).status == "released"
    assert _credits(user.id or 0) == 3
    assert len(_entries(user.id or 0, "release")) == 1
    with next(get_session()) as session:
        assert reconcile_credits(session) == []


def test_cancel_twice_releases_once(client) -> None:
    user = create_user(credits_left=3)
    with next(get_session()) as session:
        job, _ = job_service.create_job(
            session,
            user=user,
            topic="Cancel",
            tone="Professional",
        )
        job_id = job.job_id
        job_service.mark_running(session, job_id, "test-worker")

    first = client.post(f"/api/v1/cancel/{job_id}", headers=auth_headers(user))
    second = client.post(f"/api/v1/cancel/{job_id}", headers=auth_headers(user))

    assert first.status_code == 200
    assert second.status_code == 200
    assert _credits(user.id or 0) == 3
    assert _hold(job_id).status == "released"
    assert len(_entries(user.id or 0, "release")) == 1
    with next(get_session()) as session:
        assert reconcile_credits(session) == []


def test_payment_grant_writes_a_ledger_entry(monkeypatch) -> None:
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user = create_user(credits_left=3)

    with next(get_session()) as session:
        order = payment_service.create_payment_order(session, user, "basic")
    payment_id = fake.mark_captured(order.provider_order_id)

    with next(get_session()) as session:
        result = payment_service.verify_checkout_payment(
            session,
            session.get(User, user.id),
            order.provider_order_id,
            payment_id,
            "sig",
        )

    assert result.already_processed is False
    assert _credits(user.id or 0) == 23
    grant = _entries(user.id or 0, "payment")
    assert len(grant) == 1
    assert grant[0].delta == 20
    assert grant[0].idempotency_key == f"payment:{payment_id}"
    with next(get_session()) as session:
        assert reconcile_credits(session) == []


def test_full_refund_webhook_reverses_the_grant(monkeypatch) -> None:
    fake = FakeGateway()
    monkeypatch.setattr(payment_service, "gateway", fake)
    user = create_user(credits_left=3)

    with next(get_session()) as session:
        order = payment_service.create_payment_order(session, user, "basic")
    payment_id = fake.mark_captured(order.provider_order_id)
    with next(get_session()) as session:
        payment_service.verify_checkout_payment(
            session,
            session.get(User, user.id),
            order.provider_order_id,
            payment_id,
            "sig",
        )

    body = json.dumps(
        {
            "event": "refund.processed",
            "payload": {
                "refund": {
                    "entity": {
                        "id": "rfnd_seed_1",
                        "payment_id": payment_id,
                        "amount": 99900,
                        "currency": "INR",
                        "status": "processed",
                    }
                }
            },
        }
    )
    with next(get_session()) as session:
        event, already = payment_service.handle_webhook(
            session,
            body,
            "sig",
            "evt_refund_seed_1",
        )
    assert already is False
    assert event.status == "processed"
    assert _credits(user.id or 0) == 3
    refunds = _entries(user.id or 0, "payment_refund")
    assert len(refunds) == 1
    assert refunds[0].delta == -20
    with next(get_session()) as session:
        assert reconcile_credits(session) == []


async def test_daily_reconciliation_writes_an_audit_alert() -> None:
    user = create_user(credits_left=3)
    user_id = user.id or 0
    try:
        with next(get_session()) as session:
            stored = session.get(User, user_id)
            stored.credits_left = 99
            session.add(stored)
            session.commit()

        count = await reaper.reconcile_credits_job({})

        assert count >= 1
        with next(get_session()) as session:
            alert = session.exec(
                select(AuditLog)
                .where(AuditLog.action == "credits.reconciliation_mismatch")
                .order_by(AuditLog.id.desc())
            ).first()
        assert alert is not None
        assert f'"user_id": {user_id}' in alert.metadata_json
    finally:
        with next(get_session()) as session:
            stored = session.get(User, user_id)
            stored.credits_left = 3
            session.add(stored)
            session.commit()


def test_admin_adjustment_writes_a_ledger_entry(client) -> None:
    admin = create_user(is_admin=True)
    user = create_user(credits_left=3)

    response = client.post(
        f"/api/v1/admin/users/{user.id}/credits?credits=9",
        headers=auth_headers(admin),
    )

    assert response.status_code == 200
    assert _credits(user.id or 0) == 9
    adjustments = _entries(user.id or 0, "adjustment")
    assert len(adjustments) == 1
    assert adjustments[0].delta == 6
    assert adjustments[0].ref_type == "admin"
    with next(get_session()) as session:
        assert reconcile_credits(session) == []
