"""Immutable credit ledger and one-credit job holds.

The `user.credits_left` column is a cached read model kept in sync with the
ledger in the same transaction. All mutations go through this service.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ..schemas.db_models import (
    Blog,
    CreditHold,
    CreditLedger,
    Job,
    Transaction,
    User,
)


class CreditError(Exception):
    """Base class for safe credit errors."""


class InsufficientCredits(CreditError):
    pass


class CreditConflict(CreditError):
    pass


@dataclass
class CreditGrant:
    entry: CreditLedger
    already_processed: bool


class CreditService:
    def _lock_user(self, session: Session, user_id: int) -> User:
        user = session.exec(
            select(User).where(User.id == user_id).with_for_update()
        ).first()
        if not user:
            raise CreditError("User not found.")
        return user

    def ensure_account(
        self,
        session: Session,
        user_id: int,
        *,
        commit: bool = False,
    ) -> User:
        """Create the opening-balance entry for a user that has no ledger yet."""
        user = self._lock_user(session, user_id)
        existing = session.exec(
            select(CreditLedger.id).where(CreditLedger.user_id == user_id).limit(1)
        ).first()
        if existing:
            return user

        session.add(
            CreditLedger(
                user_id=user_id,
                delta=user.credits_left,
                reason="opening_balance",
                ref_type="system",
                ref_id="opening",
                idempotency_key=f"opening:{user_id}",
            )
        )
        if commit:
            session.commit()
            session.refresh(user)
        return user

    def balance(self, session: Session, user_id: int) -> int:
        self.ensure_account(session, user_id, commit=True)
        total = session.exec(
            select(func.sum(CreditLedger.delta)).where(
                CreditLedger.user_id == user_id
            )
        ).one()
        return int(total or 0)

    def hold(
        self,
        session: Session,
        user_id: int,
        job_id: str,
        *,
        amount: int = 1,
        commit: bool = True,
    ) -> CreditHold:
        if amount <= 0:
            raise CreditError("Hold amount must be positive.")

        user = self.ensure_account(session, user_id, commit=False)
        existing = session.exec(
            select(CreditHold).where(CreditHold.job_id == job_id)
        ).first()
        if existing:
            if existing.status == "released":
                raise CreditConflict("This job's credit hold was already released.")
            return existing

        if user.credits_left < amount:
            raise InsufficientCredits("Free tier limit reached. Please upgrade.")

        now = datetime.utcnow()
        hold = CreditHold(
            user_id=user_id,
            job_id=job_id,
            amount=amount,
            status="held",
            created_at=now,
            updated_at=now,
        )
        session.add(hold)
        session.add(
            CreditLedger(
                user_id=user_id,
                delta=-amount,
                reason="hold",
                ref_type="job",
                ref_id=job_id,
                idempotency_key=f"hold:{job_id}",
            )
        )
        user.credits_left -= amount
        session.add(user)

        if commit:
            try:
                session.commit()
                session.refresh(hold)
            except IntegrityError as exc:
                session.rollback()
                existing = session.exec(
                    select(CreditHold).where(CreditHold.job_id == job_id)
                ).first()
                if existing:
                    return existing
                raise CreditConflict("Could not reserve a credit for this job.") from exc
        return hold

    def capture(
        self,
        session: Session,
        user_id: int,
        job_id: str,
        *,
        commit: bool = True,
    ) -> CreditHold | None:
        self.ensure_account(session, user_id, commit=False)
        hold = session.exec(
            select(CreditHold).where(CreditHold.job_id == job_id)
        ).first()
        if not hold or hold.status != "held":
            return hold

        now = datetime.utcnow()
        hold.status = "captured"
        hold.captured_at = now
        hold.updated_at = now
        session.add(hold)
        session.add(
            CreditLedger(
                user_id=user_id,
                delta=0,
                reason="capture",
                ref_type="job",
                ref_id=job_id,
                idempotency_key=f"capture:{job_id}",
            )
        )
        if commit:
            session.commit()
            session.refresh(hold)
        return hold

    def release(
        self,
        session: Session,
        user_id: int,
        job_id: str,
        *,
        commit: bool = True,
    ) -> CreditHold | None:
        user = self.ensure_account(session, user_id, commit=False)
        hold = session.exec(
            select(CreditHold).where(CreditHold.job_id == job_id)
        ).first()
        if not hold or hold.status != "held":
            return hold

        now = datetime.utcnow()
        hold.status = "released"
        hold.released_at = now
        hold.updated_at = now
        user.credits_left += hold.amount
        session.add(hold)
        session.add(user)
        session.add(
            CreditLedger(
                user_id=user_id,
                delta=hold.amount,
                reason="release",
                ref_type="job",
                ref_id=job_id,
                idempotency_key=f"release:{job_id}",
            )
        )
        if commit:
            session.commit()
            session.refresh(hold)
        return hold

    def grant(
        self,
        session: Session,
        user_id: int,
        amount: int,
        *,
        reason: str,
        ref_type: Optional[str] = None,
        ref_id: Optional[str] = None,
        idempotency_key: str,
        commit: bool = True,
    ) -> CreditGrant:
        if amount <= 0:
            raise CreditError("Grant amount must be positive.")

        user = self.ensure_account(session, user_id, commit=False)
        existing = session.exec(
            select(CreditLedger).where(
                CreditLedger.idempotency_key == idempotency_key
            )
        ).first()
        if existing:
            if existing.user_id != user_id:
                raise CreditConflict("This grant belongs to another user.")
            return CreditGrant(entry=existing, already_processed=True)

        entry = CreditLedger(
            user_id=user_id,
            delta=amount,
            reason=reason,
            ref_type=ref_type,
            ref_id=ref_id,
            idempotency_key=idempotency_key,
        )
        user.credits_left += amount
        session.add(user)
        session.add(entry)

        if commit:
            try:
                session.commit()
                session.refresh(entry)
            except IntegrityError as exc:
                session.rollback()
                existing = session.exec(
                    select(CreditLedger).where(
                        CreditLedger.idempotency_key == idempotency_key
                    )
                ).first()
                if existing:
                    return CreditGrant(entry=existing, already_processed=True)
                raise CreditConflict("This credit grant was already processed.") from exc
        return CreditGrant(entry=entry, already_processed=False)

    def refund(
        self,
        session: Session,
        user_id: int,
        amount: int,
        *,
        reason: str = "refund",
        ref_type: Optional[str] = None,
        ref_id: Optional[str] = None,
        idempotency_key: str,
        commit: bool = True,
    ) -> CreditGrant:
        if amount <= 0:
            raise CreditError("Refund amount must be positive.")

        user = self.ensure_account(session, user_id, commit=False)
        existing = session.exec(
            select(CreditLedger).where(
                CreditLedger.idempotency_key == idempotency_key
            )
        ).first()
        if existing:
            if existing.user_id != user_id:
                raise CreditConflict("This refund belongs to another user.")
            return CreditGrant(entry=existing, already_processed=True)

        entry = CreditLedger(
            user_id=user_id,
            delta=-amount,
            reason=reason,
            ref_type=ref_type,
            ref_id=ref_id,
            idempotency_key=idempotency_key,
        )
        user.credits_left -= amount
        session.add(user)
        session.add(entry)

        if commit:
            session.commit()
            session.refresh(entry)
        return CreditGrant(entry=entry, already_processed=False)

    def adjust(
        self,
        session: Session,
        user_id: int,
        target_balance: int,
        *,
        actor_id: int,
        reason: str = "admin adjustment",
        idempotency_key: Optional[str] = None,
        commit: bool = True,
    ) -> CreditLedger | None:
        if target_balance < 0:
            raise CreditError("Balance cannot be negative.")

        user = self.ensure_account(session, user_id, commit=False)
        delta = target_balance - user.credits_left
        if delta == 0:
            return None

        entry = CreditLedger(
            user_id=user_id,
            delta=delta,
            reason="adjustment",
            ref_type="admin",
            ref_id=str(actor_id),
            idempotency_key=idempotency_key or f"adjust:{uuid4().hex}",
        )
        user.credits_left = target_balance
        session.add(user)
        session.add(entry)

        if commit:
            session.commit()
            session.refresh(entry)
        return entry

    def expire(
        self,
        session: Session,
        user_id: int,
        amount: int,
        *,
        idempotency_key: str,
        commit: bool = True,
    ) -> CreditGrant:
        if amount <= 0:
            raise CreditError("Expiry amount must be positive.")

        user = self.ensure_account(session, user_id, commit=False)
        existing = session.exec(
            select(CreditLedger).where(
                CreditLedger.idempotency_key == idempotency_key
            )
        ).first()
        if existing:
            if existing.user_id != user_id:
                raise CreditConflict("This expiry belongs to another user.")
            return CreditGrant(entry=existing, already_processed=True)

        entry = CreditLedger(
            user_id=user_id,
            delta=-amount,
            reason="expiry",
            ref_type="system",
            ref_id="expiry",
            idempotency_key=idempotency_key,
        )
        user.credits_left -= amount
        session.add(user)
        session.add(entry)

        if commit:
            session.commit()
            session.refresh(entry)
        return CreditGrant(entry=entry, already_processed=False)


credit_service = CreditService()


def reconcile_credits(session: Session) -> list[dict]:
    """Compare cached balances, ledger grants, transactions, jobs, and holds."""
    mismatches: list[dict] = []

    users = session.exec(select(User)).all()
    for user in users:
        total = session.exec(
            select(func.sum(CreditLedger.delta)).where(
                CreditLedger.user_id == user.id
            )
        ).one()
        ledger_balance = int(total or 0)
        if ledger_balance != user.credits_left:
            mismatches.append(
                {
                    "type": "user_balance_mismatch",
                    "user_id": user.id,
                    "cached": user.credits_left,
                    "ledger": ledger_balance,
                }
            )

    transactions = session.exec(select(Transaction)).all()
    for transaction in transactions:
        opening = session.exec(
            select(CreditLedger).where(
                CreditLedger.user_id == transaction.user_id,
                CreditLedger.idempotency_key == f"opening:{transaction.user_id}",
            )
        ).first()
        if opening and transaction.created_at < opening.created_at:
            # Historical transaction already represented in opening balance.
            continue

        grant = session.exec(
            select(CreditLedger).where(
                CreditLedger.idempotency_key
                == f"payment:{transaction.razorpay_payment_id}"
            )
        ).first()
        if not grant:
            mismatches.append(
                {
                    "type": "transaction_without_ledger_grant",
                    "payment_id": transaction.razorpay_payment_id,
                }
            )
        elif grant.delta != transaction.credits_added:
            mismatches.append(
                {
                    "type": "transaction_credit_mismatch",
                    "payment_id": transaction.razorpay_payment_id,
                    "transaction": transaction.credits_added,
                    "ledger": grant.delta,
                }
            )

    jobs = session.exec(select(Job)).all()
    job_ids = set()
    expected_hold_status = {
        "queued": "held",
        "running": "held",
        "succeeded": "captured",
        "failed": "released",
        "timed_out": "released",
        "cancelled": "released",
        "dead_letter": "released",
    }
    for job in jobs:
        job_ids.add(job.job_id)
        hold = session.exec(
            select(CreditHold).where(CreditHold.job_id == job.job_id)
        ).first()
        expected = expected_hold_status.get(job.status)
        if expected and (not hold or hold.status != expected):
            mismatches.append(
                {
                    "type": "job_hold_mismatch",
                    "job_id": job.job_id,
                    "job_status": job.status,
                    "expected": expected,
                    "actual": hold.status if hold else None,
                }
            )

    blogs = session.exec(select(Blog)).all()
    for blog in blogs:
        if blog.job_id in job_ids:
            continue
        hold = session.exec(
            select(CreditHold).where(CreditHold.job_id == blog.job_id)
        ).first()
        if not hold:
            # Content-only legacy rows may predate credit holds. Jobs created
            # through the service are checked above and must have a hold.
            continue
        expected = {
            "queued": "held",
            "processing": "held",
            "completed": "captured",
            "failed": "released",
            "abandoned": "released",
        }.get(blog.status)
        if expected and hold.status != expected:
            mismatches.append(
                {
                    "type": "blog_hold_mismatch",
                    "job_id": blog.job_id,
                    "blog_status": blog.status,
                    "expected": expected,
                    "actual": hold.status,
                }
            )

    return mismatches
